"""After the refactor: a source registry of Strategy functions, a retry decorator, typed config, injected I/O.

Behaviour is the same as ingest_before.py; test_ingest.py runs one set of scenarios against both.
"""

from __future__ import annotations

import csv
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from functools import wraps
from pathlib import Path
from typing import Any, ParamSpec, TypeVar

Row = Mapping[str, Any]
Record = dict[str, object]
P = ParamSpec("P")
R = TypeVar("R")


class IngestError(Exception):
    """Base error for this package."""


class ConfigError(IngestError):
    """Configuration is missing or invalid."""


class UnknownSourceError(IngestError, ValueError):
    """No reader is registered for the source type. Subclasses ValueError so old callers keep working."""


@dataclass(frozen=True, slots=True)
class IngestConfig:
    source_type: str
    location: str
    output: Path
    max_attempts: int = 3
    base_delay_seconds: float = 2.0
    timeout_seconds: float = 10.0

    def __post_init__(self) -> None:
        if not self.location:
            raise ConfigError("SOURCE_LOCATION: expected a path or URL, got an empty string")
        if self.max_attempts < 1:
            raise ConfigError(f"MAX_RETRIES: expected at least 1 attempt, got {self.max_attempts}")
        if self.base_delay_seconds < 0 or self.timeout_seconds <= 0:
            raise ConfigError("delay must be >= 0 and timeout > 0 seconds")

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> IngestConfig:
        raw_attempts = env.get("MAX_RETRIES", "3")
        try:
            max_attempts = int(raw_attempts)
        except ValueError as exc:
            raise ConfigError(f"MAX_RETRIES: expected an integer, got {raw_attempts!r}") from exc
        return cls(
            source_type=env.get("SOURCE_TYPE", "csv"),
            location=env.get("SOURCE_LOCATION", "orders.csv"),
            output=Path(env.get("OUTPUT_PATH", "orders.jsonl")),
            max_attempts=max_attempts,
        )


@dataclass(frozen=True, slots=True)
class IngestIO:
    """Every side effect the job has. Production wiring is real_io(); tests pass fakes."""

    read_text: Callable[[str], str]
    http_get: Callable[[str, float], bytes]
    write_text: Callable[[Path, str], None]
    sleep: Callable[[float], None]


def retry(
    *,
    attempts: int,
    retry_on: tuple[type[Exception], ...],
    base_delay_seconds: float,
    sleep: Callable[[float], None],
) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Retry only the listed errors, with exponential backoff: base, 2*base, 4*base, ..."""

    def decorate(fn: Callable[P, R]) -> Callable[P, R]:
        @wraps(fn)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            attempt = 1
            while True:
                try:
                    return fn(*args, **kwargs)
                except retry_on:
                    if attempt >= attempts:
                        raise
                    sleep(base_delay_seconds * 2 ** (attempt - 1))
                    attempt += 1

        return wrapper

    return decorate


SourceReader = Callable[[IngestConfig, IngestIO], Iterable[Row]]


def read_csv(config: IngestConfig, effects: IngestIO) -> Iterable[Row]:
    return list(csv.DictReader(io.StringIO(effects.read_text(config.location), newline="")))


def read_jsonl(config: IngestConfig, effects: IngestIO) -> Iterable[Row]:
    lines = io.StringIO(effects.read_text(config.location), newline=None)
    return [json.loads(line) for line in lines if line.strip()]


def read_http(config: IngestConfig, effects: IngestIO) -> Iterable[Row]:
    fetch = retry(
        attempts=config.max_attempts,
        retry_on=(urllib.error.URLError,),
        base_delay_seconds=config.base_delay_seconds,
        sleep=effects.sleep,
    )(effects.http_get)
    items: list[Row] = json.loads(fetch(config.location, config.timeout_seconds).decode("utf-8"))["items"]
    return items


class SourceRegistry:
    """Name -> reader. Built at the composition root, never a module global."""

    def __init__(self) -> None:
        self._readers: dict[str, SourceReader] = {}

    def register(self, name: str, reader: SourceReader) -> None:
        if name in self._readers:
            raise ValueError(f"source {name!r} is already registered")
        self._readers[name] = reader

    def get(self, name: str) -> SourceReader:
        try:
            return self._readers[name]
        except KeyError:
            known = ", ".join(sorted(self._readers))
            raise UnknownSourceError(f"unknown source {name} (known: {known})") from None


def default_registry() -> SourceRegistry:
    registry = SourceRegistry()
    registry.register("csv", read_csv)
    registry.register("jsonl", read_jsonl)
    registry.register("http", read_http)
    return registry


def to_record(row: Row, source_type: str) -> Record:
    # shortcut: float cents round half to even (0.125 -> 12), as before; switch to Decimal in its own change
    return {"order_id": str(row["id"]), "amount_cents": int(round(float(row["amount"]) * 100)), "source": source_type}


def ingest(config: IngestConfig, registry: SourceRegistry, effects: IngestIO) -> int:
    reader = registry.get(config.source_type)
    records = [to_record(row, config.source_type) for row in reader(config, effects)]
    effects.write_text(config.output, "".join(json.dumps(record) + "\n" for record in records))
    return len(records)


def _read_text(location: str) -> str:
    with open(location, encoding="utf-8", newline="") as handle:
        return handle.read()


def _http_get(url: str, timeout_seconds: float) -> bytes:
    with urllib.request.urlopen(url, timeout=timeout_seconds) as response:
        body: bytes = response.read()
        return body


def _write_text(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")


def real_io() -> IngestIO:
    return IngestIO(read_text=_read_text, http_get=_http_get, write_text=_write_text, sleep=time.sleep)


def main(env: Mapping[str, str] | None = None) -> int:
    config = IngestConfig.from_env(os.environ if env is None else env)
    ingest(config, default_registry(), real_io())
    return 0


if __name__ == "__main__":
    sys.exit(main())
