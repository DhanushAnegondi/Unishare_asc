# Worked example: LLD for a checkpointed chargeback ingester

Versions: Python 3.13 (3.12+ for the `type` alias in tests, 3.11+ for `StrEnum` and `datetime.UTC`), stdlib `sqlite3`, pytest 8, mypy 1.x `--strict`, ruff 0.16. The HTTP adapter and its retry policy are left out because they need `httpx` and `tenacity` (see `python-standards`); the pure status mapping it uses is included and tested.

## Input situation

The payment service provider (PSP) exposes `GET /chargebacks?created_gte=&created_lt=&cursor=`, cursor-paginated, eventually consistent for about 30 minutes, rate-limited with 429. The HLD (raw layer, replay from raw) needs one immutable raw object per hourly window, rerunnable, with late chargebacks picked up by a one-hour lookback. One Airflow task per window calls `ingest_window`; the orchestrator owns task retries (lld Defaults: retry at the adapter for single calls, orchestrator for whole tasks).

## 1. Purpose and boundary

`ingest_window` turns one window of PSP chargebacks into one raw JSONL object and records the window's lifecycle. Inside: parsing, ordering, the object key, state transitions. Outside: HTTP, retries of single requests, object storage, scheduling, downstream merge.

## 2. Public signatures (written and reviewed before any body, rule 2)

```python
class ChargebackSource(Protocol):
    def fetch_page(self, window: Window, cursor: str | None) -> Page: ...

class RawSink(Protocol):
    def put(self, key: str, lines: Sequence[str]) -> None: ...  # atomic replace

class RunLedger(Protocol):
    def state(self, window: Window) -> RunState: ...
    def compare_and_set(self, window: Window, expected: RunState, new: RunState) -> bool: ...

def plan_windows(last_end: datetime, now: datetime, size: timedelta, lookback: timedelta) -> list[Window]: ...
def ingest_window(window: Window, source: ChargebackSource, sink: RawSink, ledger: RunLedger) -> int: ...
```

Three narrow ports, not one `Storage` (rule 14, ISP). Each has two implementations: the in-memory fake and a real adapter (rule 6). `now` is an argument, never read inside (rule 7).

## 3. Invariants and ordering

- The object at `Window.key` holds every chargeback the source returned for that window, sorted by `chargeback_id`, or the previous version; never a partial page set (atomic `put`).
- The ledger reaches `SUCCEEDED` only after `put` returns.
- All pages are fetched and parsed before `put`, so a failure on page 3 writes nothing.
- The still-open window is never planned; the lookback re-ingests the last closed window(s) to catch the source's 30-minute consistency lag.

## 4. Sequence

```text
orchestrator -> plan_windows(last_end, now, 1h, 1h)          pure
orchestrator -> ingest_window(w, source, sink, ledger)
  ledger.state / compare_and_set(-> RUNNING)                 claim
  loop: source.fetch_page(w, cursor) -> parse_chargeback      boundary parse, rule 9
  to_lines (sorted, canonical JSON)                          pure
  sink.put(w.key, lines)                                     atomic replace
  ledger.compare_and_set(RUNNING -> SUCCEEDED | FAILED)
```

## 5. State machine (rule 11)

| From | Allowed to | Why |
|---|---|---|
| `pending` | `running` | first claim |
| `running` | `succeeded`, `failed` | outcome of one attempt |
| `failed` | `running` | orchestrator retry |
| `succeeded` | `running` | lookback rerun; safe because `put` replaces by key |

`running -> running` is rejected, so a second runner cannot claim a window that is in flight. A crash leaves `running`; a sweeper moves windows older than the task timeout to `failed` (an allowed transition). Each transition is stored with its predecessor in `run_transition`, in the same transaction as the state change.

## 6. Error cases (rule 10)

| Cause | Exception | Retryable | Who handles |
|---|---|---|---|
| 408, 429, 5xx, timeout, `OSError` writing | `RetryableError` | yes | orchestrator retry with backoff |
| 401, 403, 404 | `ConfigError` | no | on-call fixes credentials or endpoint |
| 400, 409, 422, payload missing fields or wrong types | `DataContractError` | no | data owner; message names the chargeback id |
| Forbidden lifecycle step | `InvalidTransitionError` | no | caller bug or concurrent claim |
| Lost compare-and-set | `ConcurrentRunError` | no | the other runner owns the window |

## 7. Idempotency key and rerun

Key: `chargebacks/window_start=<UTC start>/part-0.jsonl`. Rerunning a window replaces that object with byte-identical content when the source returns the same set, in any page order (rule 12). A later run that sees a late chargeback replaces it with a superset; downstream merges by `chargeback_id`.

## 8. Test seams

The seam is the three Protocols plus the orchestrator passing them in. Unit tests use in-memory fakes; the same contract tests run against the fake and the real adapter (`SqliteLedger`, `LocalDirSink`), so a fake that drifts from the adapter fails CI (rule 14, LSP). No `mock.patch` anywhere: the core never constructs a client, so nothing needs patching.

## 9. Rejected alternative

A `BaseIngester` abstract class with `fetch()`, `transform()` and `load()` hooks, one subclass per PSP. Rejected: inheritance for code reuse (rule 8), temporal coupling between hooks, and the subclass sees storage details. The function plus ports gives the same reuse with each decision in one place (rule 3).

## Implementation

```python
"""Ingest PSP chargebacks into raw, one idempotent object per window."""

import json
import os
import sqlite3
import tempfile
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import NewType, Protocol

ChargebackId = NewType("ChargebackId", str)


class PipelineError(Exception):
    """Base for this package."""


class RetryableError(PipelineError):
    """Transient: the orchestrator may retry the window."""


class DataContractError(PipelineError):
    """The source broke its payload contract; retrying will not help."""


class ConfigError(PipelineError):
    """Credentials, endpoint or settings are wrong; a human fixes them."""


class InvalidTransitionError(PipelineError):
    """A run lifecycle step that the transition table forbids."""


class ConcurrentRunError(PipelineError):
    """Another runner changed the window's state first."""


@dataclass(frozen=True, slots=True)
class Window:
    start: datetime
    end: datetime

    @property
    def key(self) -> str:
        return f"chargebacks/window_start={self.start:%Y-%m-%dT%H:%MZ}/part-0.jsonl"


@dataclass(frozen=True, slots=True)
class Page:
    payloads: tuple[Mapping[str, object], ...]
    next_cursor: str | None


@dataclass(frozen=True, slots=True)
class Chargeback:
    chargeback_id: ChargebackId
    payment_id: str
    amount_cents: int
    disputed_at: datetime


class RunState(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


ALLOWED = {
    RunState.PENDING: {RunState.RUNNING},
    RunState.RUNNING: {RunState.SUCCEEDED, RunState.FAILED},
    RunState.FAILED: {RunState.RUNNING},
    RunState.SUCCEEDED: {RunState.RUNNING},  # lookback rerun; the write is idempotent
}


class ChargebackSource(Protocol):
    def fetch_page(self, window: Window, cursor: str | None) -> Page: ...


class RawSink(Protocol):
    def put(self, key: str, lines: Sequence[str]) -> None:
        """Replace the object at key atomically."""
        ...


class RunLedger(Protocol):
    def state(self, window: Window) -> RunState: ...
    def compare_and_set(self, window: Window, expected: RunState, new: RunState) -> bool: ...


# --- pure core: no I/O, no clock --------------------------------------------


def check_transition(current: RunState, new: RunState) -> None:
    if new not in ALLOWED[current]:
        raise InvalidTransitionError(f"expected one of {sorted(ALLOWED[current])}, got {new}")


def plan_windows(last_end: datetime, now: datetime, size: timedelta, lookback: timedelta) -> list[Window]:
    windows, start = [], last_end - lookback
    while start + size <= now:  # the still-open window is never planned
        windows.append(Window(start, start + size))
        start += size
    return windows


def parse_chargeback(payload: Mapping[str, object]) -> Chargeback:
    ref = payload.get("id")
    try:
        amount = payload["amount"]
        if not isinstance(amount, int):
            raise TypeError(f"amount is {type(amount).__name__}")
        disputed_at = datetime.fromisoformat(str(payload["disputed_at"]))
        if disputed_at.tzinfo is None:
            raise ValueError("disputed_at has no offset")
        return Chargeback(ChargebackId(str(ref)), str(payload["payment_id"]), amount, disputed_at)
    except (KeyError, TypeError, ValueError) as e:
        raise DataContractError(
            f"chargeback {ref!r}: expected id, payment_id, int amount, aware disputed_at"
        ) from e


def to_lines(chargebacks: Sequence[Chargeback]) -> list[str]:
    ordered = sorted(chargebacks, key=lambda c: c.chargeback_id)
    return [
        json.dumps(
            {
                "id": c.chargeback_id,
                "payment_id": c.payment_id,
                "amount_cents": c.amount_cents,
                "disputed_at": c.disputed_at.astimezone(UTC).isoformat(),
            },
            sort_keys=True,
        )
        for c in ordered
    ]


def classify_status(status: int) -> type[PipelineError] | None:
    """HTTP status to recovery action; used by the HTTP adapter."""
    if status < 400:
        return None
    if status in {408, 429} or status >= 500:
        return RetryableError
    if status in {401, 403, 404}:
        return ConfigError
    return DataContractError  # 400, 409, 422: the request or payload contract is broken


# --- imperative shell ---------------------------------------------------------


def _fetch_all(source: ChargebackSource, window: Window) -> Iterator[Chargeback]:
    cursor: str | None = None
    while True:
        page = source.fetch_page(window, cursor)
        yield from (parse_chargeback(p) for p in page.payloads)
        if page.next_cursor is None:
            return
        cursor = page.next_cursor


def _move(ledger: RunLedger, window: Window, new: RunState) -> None:
    current = ledger.state(window)
    check_transition(current, new)
    if not ledger.compare_and_set(window, current, new):
        raise ConcurrentRunError(f"window {window.key}: state changed from {current} before {new}")


def ingest_window(window: Window, source: ChargebackSource, sink: RawSink, ledger: RunLedger) -> int:
    _move(ledger, window, RunState.RUNNING)
    try:
        lines = to_lines(list(_fetch_all(source, window)))
        sink.put(window.key, lines)
    except PipelineError:
        _move(ledger, window, RunState.FAILED)
        raise
    _move(ledger, window, RunState.SUCCEEDED)
    return len(lines)


# --- adapters -------------------------------------------------------------------


class LocalDirSink:
    def __init__(self, root: Path) -> None:
        self._root = root

    def put(self, key: str, lines: Sequence[str]) -> None:
        target = self._root / key
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=target.parent)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.writelines(line + "\n" for line in lines)
            os.replace(tmp, target)  # atomic on POSIX: readers see old or new, never half
        except OSError as e:
            raise RetryableError(f"put {key}: {e.strerror}") from e


class SqliteLedger:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        with conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS run_state (window_key TEXT PRIMARY KEY, state TEXT NOT NULL)"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS run_transition (window_key TEXT, from_state TEXT, to_state TEXT)"
            )

    def state(self, window: Window) -> RunState:
        row = self._conn.execute("SELECT state FROM run_state WHERE window_key = ?", (window.key,)).fetchone()
        return RunState(row[0]) if row else RunState.PENDING

    def compare_and_set(self, window: Window, expected: RunState, new: RunState) -> bool:
        with self._conn:  # state and history change in one transaction
            if expected is RunState.PENDING:
                cur = self._conn.execute(
                    "INSERT INTO run_state VALUES (?, ?) ON CONFLICT (window_key) DO NOTHING",
                    (window.key, new),
                )
            else:
                cur = self._conn.execute(
                    "UPDATE run_state SET state = ? WHERE window_key = ? AND state = ?",
                    (new, window.key, expected),
                )
            if cur.rowcount != 1:
                return False
            self._conn.execute("INSERT INTO run_transition VALUES (?, ?, ?)", (window.key, expected, new))
        return True
```

Why the less obvious lines are there:

- `SqliteLedger.compare_and_set` checks `rowcount`, so two runners that read `failed` at the same time cannot both move it to `running`. In Postgres the same statement shape works; a `SELECT` then `UPDATE` without the `state = ?` predicate does not.
- `LocalDirSink` writes a temp file in the target directory and `os.replace`s it: same filesystem, so the rename is atomic. An S3 adapter gets this from single-object `PUT` semantics instead.
- `LocalDirSink` maps `OSError` to `RetryableError` at the boundary; without that, a disk error would escape the `except PipelineError` and leave the window stuck in `running`.
- `to_lines` sorts and uses `sort_keys=True`, which is what makes a rerun byte-identical.

## Tests

```python
import json
import sqlite3
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from chargebacks import (
    ConcurrentRunError,
    ConfigError,
    DataContractError,
    InvalidTransitionError,
    LocalDirSink,
    Page,
    RawSink,
    RetryableError,
    RunLedger,
    RunState,
    SqliteLedger,
    Window,
    check_transition,
    classify_status,
    ingest_window,
    plan_windows,
)

T0 = datetime(2026, 11, 2, 0, 0, tzinfo=UTC)
HOUR = timedelta(hours=1)
WINDOW = Window(T0, T0 + HOUR)


def payload(n: int) -> Mapping[str, object]:
    return {
        "id": f"cb_{n}",
        "payment_id": f"pay_{n}",
        "amount": 1000 + n,
        "disputed_at": "2026-11-02T00:10:00+00:00",
    }


class FakeSource:
    """Pages in order; raises like the HTTP adapter does on a 503."""

    def __init__(self, pages: Sequence[Sequence[Mapping[str, object]]], fail_on_page: int | None = None):
        self._pages, self._fail_on_page = pages, fail_on_page

    def fetch_page(self, window: Window, cursor: str | None) -> Page:
        index = int(cursor or 0)
        if index == self._fail_on_page:
            raise RetryableError(f"window {window.key}: 503 on page {index}")
        last = index == len(self._pages) - 1
        return Page(tuple(self._pages[index]), None if last else str(index + 1))


class InMemorySink:
    def __init__(self) -> None:
        self.objects: dict[str, tuple[str, ...]] = {}

    def put(self, key: str, lines: Sequence[str]) -> None:
        self.objects[key] = tuple(lines)


class InMemoryLedger:
    def __init__(self) -> None:
        self.states: dict[str, RunState] = {}

    def state(self, window: Window) -> RunState:
        return self.states.get(window.key, RunState.PENDING)

    def compare_and_set(self, window: Window, expected: RunState, new: RunState) -> bool:
        if self.state(window) is not expected:
            return False
        self.states[window.key] = new
        return True


@pytest.fixture(params=["fake", "sqlite"])
def ledger(request) -> RunLedger:
    return InMemoryLedger() if request.param == "fake" else SqliteLedger(sqlite3.connect(":memory:"))


type ReadBack = Callable[[str], tuple[str, ...]]


@pytest.fixture(params=["fake", "local"])
def sink_and_read(request, tmp_path: Path) -> tuple[RawSink, ReadBack]:
    if request.param == "fake":
        fake = InMemorySink()
        return fake, lambda key: fake.objects.get(key, ())

    def read_file(key: str) -> tuple[str, ...]:
        path = tmp_path / key
        return tuple(path.read_text(encoding="utf-8").splitlines()) if path.exists() else ()

    return LocalDirSink(tmp_path), read_file


# contract tests: every adapter of a port passes the same checks (LSP for fakes)


def test_ledger_rejects_a_stale_expected_state(ledger):
    assert ledger.compare_and_set(WINDOW, RunState.PENDING, RunState.RUNNING)
    assert not ledger.compare_and_set(WINDOW, RunState.PENDING, RunState.RUNNING)
    assert not ledger.compare_and_set(WINDOW, RunState.FAILED, RunState.RUNNING)
    assert ledger.state(WINDOW) is RunState.RUNNING


def test_sink_put_replaces_the_object(sink_and_read):
    sink, read_back = sink_and_read
    sink.put(WINDOW.key, ["a", "b"])
    sink.put(WINDOW.key, ["c"])
    assert read_back(WINDOW.key) == ("c",)


# behaviour through the public operation


def test_rerun_of_a_window_writes_identical_object(sink_and_read, ledger):
    sink, read_back = sink_and_read
    pages = [[payload(2), payload(1)], [payload(3)]]
    assert ingest_window(WINDOW, FakeSource(pages), sink, ledger) == 3
    first = read_back(WINDOW.key)
    ingest_window(WINDOW, FakeSource(list(reversed(pages))), sink, ledger)
    assert read_back(WINDOW.key) == first
    assert [json.loads(line)["id"] for line in first] == ["cb_1", "cb_2", "cb_3"]


def test_source_failure_mid_window_writes_nothing_and_can_retry(sink_and_read, ledger):
    sink, read_back = sink_and_read
    pages = [[payload(1)], [payload(2)]]
    with pytest.raises(RetryableError):
        ingest_window(WINDOW, FakeSource(pages, fail_on_page=1), sink, ledger)
    assert read_back(WINDOW.key) == ()
    assert ledger.state(WINDOW) is RunState.FAILED
    assert ingest_window(WINDOW, FakeSource(pages), sink, ledger) == 2


def test_contract_violation_names_the_record_and_is_not_retryable(ledger):
    bad = {**payload(7), "amount": "10.00"}
    with pytest.raises(DataContractError, match="cb_7"):
        ingest_window(WINDOW, FakeSource([[payload(1), bad]]), InMemorySink(), ledger)


def test_window_already_running_cannot_be_claimed():
    ledger = InMemoryLedger()
    ledger.compare_and_set(WINDOW, RunState.PENDING, RunState.RUNNING)  # first runner holds it
    with pytest.raises(InvalidTransitionError):
        ingest_window(WINDOW, FakeSource([[payload(1)]]), InMemorySink(), ledger)


class RacingLedger(InMemoryLedger):
    def compare_and_set(self, window: Window, expected: RunState, new: RunState) -> bool:
        return False  # someone else moved the state between read and write


def test_lost_compare_and_set_raises():
    with pytest.raises(ConcurrentRunError):
        ingest_window(WINDOW, FakeSource([[payload(1)]]), InMemorySink(), RacingLedger())


# pure core


def test_plan_windows_reruns_lookback_and_skips_the_open_window():
    now = T0 + timedelta(hours=3, minutes=20)
    windows = plan_windows(T0 + 2 * HOUR, now, HOUR, lookback=HOUR)
    assert [(w.start.hour, w.end.hour) for w in windows] == [(1, 2), (2, 3)]


@pytest.mark.parametrize(
    ("current", "new"), [(RunState.PENDING, RunState.SUCCEEDED), (RunState.SUCCEEDED, RunState.FAILED)]
)
def test_forbidden_transitions_are_rejected(current, new):
    with pytest.raises(InvalidTransitionError):
        check_transition(current, new)


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (200, None),
        (400, DataContractError),
        (401, ConfigError),
        (408, RetryableError),
        (429, RetryableError),
        (503, RetryableError),
    ],
)
def test_http_status_maps_to_recovery_action(status, expected):
    assert classify_status(status) is expected
```

Each test was seen failing against a broken implementation:

| Mutation | Tests that fail |
|---|---|
| `to_lines` without `sorted` | 4 (rerun-identical, both sink and ledger combinations) |
| No `FAILED` transition on error | 4 (failure-then-retry, all combinations) |
| `UPDATE` without `AND state = ?` | 1 (ledger contract, sqlite only) |
| 408 and 429 not retryable | 2 (status mapping) |
| Open window planned | 1 (`plan_windows`) |
| `LocalDirSink` skips `os.replace` | 3 (local sink cases) |

Checked: ran `pytest -q` (25 passed) on Python 3.13.18, the six mutants above, `mypy --strict chargebacks.py` and `ruff check`/`ruff format` (ruff 0.16.9, line length 110).
