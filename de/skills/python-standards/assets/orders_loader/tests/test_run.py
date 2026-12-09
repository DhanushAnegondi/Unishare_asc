from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from orders_loader.boundary import Order
from orders_loader.run import Checkpoint, Exit, FileCheckpointStore, Policy, TransientError, load
from orders_loader.sinks import InMemoryOrderSink

EMAIL = "planted.person@example.com"
EMAIL_DOMAIN = "@example.com"
POLICY = Policy(
    lookback=timedelta(hours=1), max_reject_ratio=0.02, min_rejects=5, deadline=float("inf")
)


def item(key: str, minute: int, amount: str = "10.00") -> dict[str, object]:
    return {
        "order_id": key,
        "status": "paid",
        "amount": amount,
        "updated_at": f"2026-11-02T10:{minute:02d}:00+00:00",
        "seq": 1,
        "customer_email": EMAIL,
    }


class RecordedSource:
    def __init__(
        self, pages: dict[str | None, list[dict[str, object]] | bytes], order: list[str | None]
    ) -> None:
        self._pages = pages
        self._order = order
        self.calls: list[tuple[datetime | None, str | None]] = []
        self.fail_at: str | None = None

    def page(self, since: datetime | None, cursor: str | None) -> bytes:
        self.calls.append((since, cursor))
        if cursor is not None and cursor == self.fail_at:
            self.fail_at = None
            raise TransientError("503 from vendor")
        body = self._pages[cursor]
        if isinstance(body, bytes):
            return body
        position = self._order.index(cursor)
        following = self._order[position + 1] if position + 1 < len(self._order) else None
        return json.dumps({"items": body, "next_cursor": following}).encode()


class SinkFailingOnce:
    def __init__(self, fail_on_call: int) -> None:
        self._inner = InMemoryOrderSink()
        self._calls = 0
        self._fail_on_call = fail_on_call

    def upsert(self, orders: Sequence[Order]) -> None:
        self._calls += 1
        if self._calls == self._fail_on_call:
            raise TransientError("connection reset")
        self._inner.upsert(orders)

    def get(self, order_id: str) -> Order | None:
        return self._inner.get(order_id)


class StoreCrashingOnFirstSave:
    def __init__(self, path: Path) -> None:
        self._inner = FileCheckpointStore(path)
        self.crashed = False

    def load(self) -> Checkpoint:
        return self._inner.load()

    def save(self, checkpoint: Checkpoint) -> None:
        if not self.crashed:
            self.crashed = True
            raise TransientError("killed after the sink commit")
        self._inner.save(checkpoint)


def amount_of(sink: InMemoryOrderSink, key: str) -> Decimal | None:
    held = sink.get(key)
    return None if held is None else held.amount


def three_pages() -> RecordedSource:
    return RecordedSource(
        {
            None: [item("A", 1), item("B", 59)],
            "c2": [item("C", 3)],
            "c3": [item("D", 9), item("A", 4, "11.00")],
        },
        [None, "c2", "c3"],
    )


def test_finished_run_stores_a_watermark_and_no_resume_cursor(tmp_path: Path) -> None:
    store = FileCheckpointStore(tmp_path / "cp.json")
    code, stats = load(three_pages(), InMemoryOrderSink(), store, POLICY, clock=lambda: 0.0)
    assert (code, stats.loaded) == (Exit.OK, 5)
    assert store.load() == Checkpoint(
        watermark=datetime(2026, 11, 2, 10, 59, tzinfo=UTC), last_rows_in=5
    )


def test_next_run_reads_from_watermark_minus_lookback(tmp_path: Path) -> None:
    store = FileCheckpointStore(tmp_path / "cp.json")
    load(three_pages(), InMemoryOrderSink(), store, POLICY, clock=lambda: 0.0)
    again = three_pages()
    load(again, InMemoryOrderSink(), store, POLICY, clock=lambda: 0.0)
    assert again.calls[0] == (datetime(2026, 11, 2, 9, 59, tzinfo=UTC), None)


def test_transient_failure_keeps_the_last_committed_cursor_and_the_same_since(
    tmp_path: Path,
) -> None:
    store = FileCheckpointStore(tmp_path / "cp.json")
    source = three_pages()
    source.fail_at = "c3"
    code, _ = load(source, InMemoryOrderSink(), store, POLICY, clock=lambda: 0.0)
    assert code is Exit.RETRY
    assert store.load().resume_cursor == "c3"
    assert store.load().watermark is None
    resumed = three_pages()
    sink = InMemoryOrderSink()
    assert load(resumed, sink, store, POLICY, clock=lambda: 0.0)[0] is Exit.OK
    assert resumed.calls == [(None, "c3")]
    assert store.load().watermark == datetime(2026, 11, 2, 10, 59, tzinfo=UTC)


def test_checkpoint_does_not_move_when_the_sink_write_fails(tmp_path: Path) -> None:
    store = FileCheckpointStore(tmp_path / "cp.json")
    code, _ = load(three_pages(), SinkFailingOnce(fail_on_call=2), store, POLICY, clock=lambda: 0.0)
    assert code is Exit.RETRY
    assert store.load().resume_cursor == "c2"


def test_crash_after_commit_before_checkpoint_replays_the_page_and_converges(
    tmp_path: Path,
) -> None:
    store = StoreCrashingOnFirstSave(tmp_path / "cp.json")
    sink = InMemoryOrderSink()
    assert load(three_pages(), sink, store, POLICY, clock=lambda: 0.0)[0] is Exit.RETRY
    assert load(three_pages(), sink, store, POLICY, clock=lambda: 0.0)[0] is Exit.OK
    assert [amount_of(sink, k) for k in "ABCD"] == [
        Decimal("11.00"),
        Decimal("10.00"),
        Decimal("10.00"),
        Decimal("10.00"),
    ]


def test_one_bad_row_on_a_short_final_page_does_not_fail_the_run(tmp_path: Path) -> None:
    rows = [item(f"K{n}", n % 60) for n in range(100)]
    source = RecordedSource(
        {None: rows, "last": [item("X", 1), item("Y", 2), item("Z", 3, "bad")]}, [None, "last"]
    )
    code, stats = load(
        source,
        InMemoryOrderSink(),
        FileCheckpointStore(tmp_path / "cp.json"),
        POLICY,
        clock=lambda: 0.0,
    )
    assert (code, stats.rows_in, stats.rejected) == (Exit.OK, 103, 1)


def test_a_single_reject_in_a_small_run_is_counted_not_fatal(tmp_path: Path) -> None:
    source = RecordedSource(
        {None: [*(item(f"K{n}", n) for n in range(9)), item("Z", 9, "bad")]}, [None]
    )
    store = FileCheckpointStore(tmp_path / "cp.json")
    code, stats = load(source, InMemoryOrderSink(), store, POLICY, clock=lambda: 0.0)
    assert (code, stats.loaded, stats.rejected) == (Exit.OK, 9, 1)


def test_rejects_bunched_on_one_page_are_judged_against_the_whole_run(tmp_path: Path) -> None:
    rows = [item(f"K{n}", n % 60) for n in range(100)]
    bunched = [item(f"B{n}", n, "bad") for n in range(5)] + [item(f"G{n}", n) for n in range(5)]
    source = RecordedSource({None: rows, "c2": bunched}, [None, "c2"])
    policy = Policy(timedelta(hours=1), 0.05, 5, deadline=float("inf"))
    store = FileCheckpointStore(tmp_path / "cp.json")
    code, stats = load(source, InMemoryOrderSink(), store, policy, clock=lambda: 0.0)
    assert (code, stats.rows_in, stats.rejected) == (Exit.OK, 110, 5)


def earlier_run(path: Path, rows_in: int) -> Path:
    path.write_text(
        json.dumps(
            {
                "watermark": "2026-11-02T09:00:00+00:00",
                "resume_cursor": None,
                "run_max": None,
                "last_rows_in": rows_in,
            }
        ),
        encoding="utf-8",
    )
    return path


def test_rejects_bunched_on_the_first_page_are_judged_against_the_last_run(tmp_path: Path) -> None:
    bunched = [item(f"B{n}", n, "bad") for n in range(5)] + [item(f"G{n}", n) for n in range(5)]
    rows = [item(f"K{n}", n % 60) for n in range(100)]
    source = RecordedSource({None: bunched, "c2": rows}, [None, "c2"])
    policy = Policy(timedelta(hours=1), 0.05, 5, deadline=float("inf"))
    store = FileCheckpointStore(earlier_run(tmp_path / "cp.json", 110))
    code, stats = load(source, InMemoryOrderSink(), store, policy, clock=lambda: 0.0)
    assert (code, stats.rows_in, stats.rejected) == (Exit.OK, 110, 5)


def test_a_run_smaller_than_the_last_is_judged_on_its_own_total_at_the_end(tmp_path: Path) -> None:
    bunched = [item(f"B{n}", n, "bad") for n in range(5)] + [item(f"G{n}", n) for n in range(5)]
    source = RecordedSource(
        {None: bunched, "c2": [item(f"K{n}", n) for n in range(10)]}, [None, "c2"]
    )
    policy = Policy(timedelta(hours=1), 0.05, 5, deadline=float("inf"))
    store = FileCheckpointStore(earlier_run(tmp_path / "cp.json", 1000))
    code, stats = load(source, InMemoryOrderSink(), store, policy, clock=lambda: 0.0)
    assert (code, stats.rows_in, stats.rejected) == (Exit.FATAL, 20, 5)
    assert store.load().resume_cursor == "c2"


def test_a_checkpoint_written_before_the_run_total_was_stored_still_loads(tmp_path: Path) -> None:
    path = tmp_path / "cp.json"
    path.write_text(
        json.dumps({"watermark": "2026-11-02T09:00:00+00:00", "resume_cursor": "c2"}),
        encoding="utf-8",
    )
    assert FileCheckpointStore(path).load() == Checkpoint(
        watermark=datetime(2026, 11, 2, 9, 0, tzinfo=UTC), resume_cursor="c2"
    )


def test_rejects_over_the_run_threshold_fail_without_moving_the_checkpoint(tmp_path: Path) -> None:
    store = FileCheckpointStore(tmp_path / "cp.json")
    bad = [item(f"B{n}", n, "bad") for n in range(6)]
    source = RecordedSource({None: [item("A", 1)], "c2": [*bad, item("C", 7)]}, [None, "c2"])
    code, stats = load(source, InMemoryOrderSink(), store, POLICY, clock=lambda: 0.0)
    assert (code, stats.rejected) == (Exit.FATAL, 6)
    assert store.load() == Checkpoint(
        resume_cursor="c2", run_max=datetime(2026, 11, 2, 10, 1, tzinfo=UTC)
    )


def test_contract_failure_log_holds_no_payload(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    source = RecordedSource({None: json.dumps({"items": [item("A", 1)]}).encode()}, [None])
    with caplog.at_level(logging.INFO, logger="orders_loader"):
        code, _ = load(
            source,
            InMemoryOrderSink(),
            FileCheckpointStore(tmp_path / "cp.json"),
            POLICY,
            clock=lambda: 0.0,
        )
    assert code is Exit.FATAL
    assert "next_cursor" in caplog.text
    assert EMAIL_DOMAIN not in caplog.text


def test_deadline_stops_between_pages_with_the_resume_cursor_saved(tmp_path: Path) -> None:
    store = FileCheckpointStore(tmp_path / "cp.json")
    ticks = iter([0.0, 0.0, 5.0])
    policy = Policy(timedelta(hours=1), 0.02, 5, deadline=5.0)
    code, stats = load(three_pages(), InMemoryOrderSink(), store, policy, clock=lambda: next(ticks))
    assert (code, stats.pages) == (Exit.PARTIAL, 2)
    assert store.load().resume_cursor == "c3"


def test_exit_codes_are_distinct_for_the_scheduler() -> None:
    assert len({Exit.OK, Exit.PARTIAL, Exit.FATAL, Exit.RETRY}) == 4
