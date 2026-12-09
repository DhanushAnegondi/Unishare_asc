"""Characterization tests that pin ingest_before.py, then hold ingest_after.py to the same behaviour.

pytest-style (plain functions, plain assert, no fixtures), so pytest or a stdlib loop can run them.
Expected values are derived by hand from the inputs, never by calling the code under test.
"""

from __future__ import annotations

import io
import json
import tempfile
import urllib.error
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from unittest import mock

import ingest_after as after
import ingest_before as before

HttpStep = bytes | Exception


@dataclass
class Outcome:
    lines: list[dict[str, object]] | None = None
    error: Exception | None = None
    sleeps: list[float] = field(default_factory=list)
    http_calls: int = 0


class ScriptedHttp:
    """Fake HTTP: returns or raises the next scripted step and counts calls."""

    def __init__(self, steps: list[HttpStep]) -> None:
        self._steps = list(steps)
        self.calls = 0

    def next_body(self) -> bytes:
        self.calls += 1
        step = self._steps.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


def parse_lines(text: str) -> list[dict[str, object]]:
    return [json.loads(line) for line in text.splitlines()]


def run_before(env: Mapping[str, str], files: Mapping[str, str], http: list[HttpStep]) -> Outcome:
    """Legacy seam: the only way in is patching globals. That is the cost the refactor removes."""
    outcome = Outcome()
    scripted = ScriptedHttp(http)
    with tempfile.TemporaryDirectory() as tmp:
        for name, text in files.items():
            Path(tmp, name).write_text(text, encoding="utf-8")
        location = env["SOURCE_LOCATION"]
        output = Path(tmp, "out.jsonl")
        config = {
            "source_type": env["SOURCE_TYPE"],
            "location": str(Path(tmp, location)) if location in files else location,
            "output": str(output),
            "max_retries": int(env.get("MAX_RETRIES", "3")),
        }
        fake_urlopen = lambda url, timeout: io.BytesIO(scripted.next_body())  # noqa: E731
        with mock.patch.dict(before.CONFIG, config), \
                mock.patch("urllib.request.urlopen", fake_urlopen), \
                mock.patch("time.sleep", outcome.sleeps.append):
            try:
                before.main()  # type: ignore[no-untyped-call]  # legacy code has no annotations
                outcome.lines = parse_lines(output.read_text(encoding="utf-8"))
            except Exception as exc:  # the scenario asserts on it
                outcome.error = exc
    outcome.http_calls = scripted.calls
    return outcome


def run_after(env: Mapping[str, str], files: Mapping[str, str], http: list[HttpStep]) -> Outcome:
    """New seam: hand in fakes for every effect. No patching."""
    outcome = Outcome()
    scripted = ScriptedHttp(http)
    written: dict[str, str] = {}
    effects = after.IngestIO(
        read_text=lambda location: files[location],
        http_get=lambda url, timeout: scripted.next_body(),
        write_text=lambda path, text: written.__setitem__(str(path), text),
        sleep=outcome.sleeps.append,
    )
    try:
        config = after.IngestConfig.from_env({**env, "OUTPUT_PATH": "out.jsonl"})
        after.ingest(config, after.default_registry(), effects)
        outcome.lines = parse_lines(written["out.jsonl"])
    except Exception as exc:  # the scenario asserts on it
        outcome.error = exc
    outcome.http_calls = scripted.calls
    return outcome


Driver = Callable[[Mapping[str, str], Mapping[str, str], list[HttpStep]], Outcome]
# Step 1 of the refactor ran with {"before": run_before} only; "after" was added once it existed.
DRIVERS: dict[str, Driver] = {"before": run_before, "after": run_after}
OK_BODY = b'{"items": [{"id": 3, "amount": "1.00"}]}'


def raises(exc_type: type[Exception], fn: Callable[[], object]) -> Exception:
    try:
        fn()
    except exc_type as exc:
        return exc
    raise AssertionError(f"expected {exc_type.__name__}")


# Characterization: every scenario runs against both versions.

def test_csv_rows_become_cent_records() -> None:
    files = {"orders.csv": "id,amount\n1,19.99\n2,5\n3,0.125\n"}
    for name, run in DRIVERS.items():
        result = run({"SOURCE_TYPE": "csv", "SOURCE_LOCATION": "orders.csv"}, files, [])
        assert result.lines == [
            {"order_id": "1", "amount_cents": 1999, "source": "csv"},
            {"order_id": "2", "amount_cents": 500, "source": "csv"},
            {"order_id": "3", "amount_cents": 12, "source": "csv"},  # pinned quirk: half to even
        ], name


def test_jsonl_skips_blank_lines_and_stringifies_ids() -> None:
    files = {"orders.jsonl": '{"id": 7, "amount": "0.10"}\n\n{"id": "8", "amount": 2.5}\n'}
    for name, run in DRIVERS.items():
        result = run({"SOURCE_TYPE": "jsonl", "SOURCE_LOCATION": "orders.jsonl"}, files, [])
        assert result.lines == [
            {"order_id": "7", "amount_cents": 10, "source": "jsonl"},
            {"order_id": "8", "amount_cents": 250, "source": "jsonl"},
        ], name


def test_http_retries_with_backoff_then_succeeds() -> None:
    down = urllib.error.URLError("connection refused")
    for name, run in DRIVERS.items():
        result = run({"SOURCE_TYPE": "http", "SOURCE_LOCATION": "https://api.example/orders"}, {}, [down, down, OK_BODY])
        assert result.lines == [{"order_id": "3", "amount_cents": 100, "source": "http"}], name
        assert (result.http_calls, result.sleeps) == (3, [2, 4]), name


def test_http_gives_up_after_max_attempts() -> None:
    down = urllib.error.URLError("connection refused")
    for name, run in DRIVERS.items():
        result = run({"SOURCE_TYPE": "http", "SOURCE_LOCATION": "https://api.example/orders"}, {}, [down] * 5)
        assert isinstance(result.error, urllib.error.URLError) and result.lines is None, name
        assert (result.http_calls, result.sleeps) == (3, [2, 4]), name


def test_http_404_is_retried_like_any_url_error() -> None:
    """Pinned quirk: HTTPError subclasses URLError, so a 404 is retried. Fix it in its own change."""
    missing = urllib.error.HTTPError("https://api.example/orders", 404, "Not Found", None, None)  # type: ignore[arg-type]
    for name, run in DRIVERS.items():
        result = run({"SOURCE_TYPE": "http", "SOURCE_LOCATION": "https://api.example/orders"}, {}, [missing, OK_BODY])
        assert result.http_calls == 2 and result.lines is not None, name


def test_unknown_source_is_a_value_error_naming_the_type() -> None:
    for name, run in DRIVERS.items():
        result = run({"SOURCE_TYPE": "ftp", "SOURCE_LOCATION": "ftp://x"}, {}, [])
        assert isinstance(result.error, ValueError) and "unknown source ftp" in str(result.error), name
        assert result.http_calls == 0, name


# Unit tests for the new seams (after only).

def test_registry_rejects_a_duplicate_name() -> None:
    registry = after.default_registry()
    error = raises(ValueError, lambda: registry.register("csv", after.read_csv))
    assert "already registered" in str(error)


def test_unknown_source_error_lists_known_sources() -> None:
    error = raises(after.UnknownSourceError, lambda: after.default_registry().get("ftp"))
    assert "known: csv, http, jsonl" in str(error)


def test_a_new_source_plugs_in_without_editing_ingest() -> None:
    registry = after.SourceRegistry()
    registry.register("inline", lambda config, effects: [{"id": 1, "amount": "2.00"}])
    written: dict[str, str] = {}
    effects = after.IngestIO(lambda _: "", lambda u, t: b"", lambda p, t: written.__setitem__(str(p), t), lambda s: None)
    config = after.IngestConfig(source_type="inline", location="n/a", output=Path("x.jsonl"))
    assert after.ingest(config, registry, effects) == 1
    assert parse_lines(written["x.jsonl"]) == [{"order_id": "1", "amount_cents": 200, "source": "inline"}]


def test_retry_does_not_retry_errors_outside_retry_on() -> None:
    sleeps: list[float] = []
    calls: list[int] = []

    def flaky() -> None:
        calls.append(1)
        raise KeyError("not retryable")

    wrapped = after.retry(attempts=3, retry_on=(OSError,), base_delay_seconds=1.0, sleep=sleeps.append)(flaky)
    raises(KeyError, wrapped)
    assert (len(calls), sleeps) == (1, [])


def test_config_rejects_a_non_integer_retry_count() -> None:
    error = raises(after.ConfigError, lambda: after.IngestConfig.from_env({"MAX_RETRIES": "three"}))
    assert "MAX_RETRIES" in str(error) and "'three'" in str(error)


def test_config_rejects_zero_attempts() -> None:
    raises(after.ConfigError, lambda: after.IngestConfig.from_env({"MAX_RETRIES": "0"}))
