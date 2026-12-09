from __future__ import annotations

import json
import logging
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from enum import IntEnum
from pathlib import Path
from typing import Protocol

from orders_loader.boundary import ContractError, parse_page
from orders_loader.sinks import OrderSink

log = logging.getLogger("orders_loader")


class Exit(IntEnum):
    OK = 0
    PARTIAL = 3
    FATAL = 65
    RETRY = 75


class TransientError(Exception):
    pass


class Source(Protocol):
    def page(self, since: datetime | None, cursor: str | None) -> bytes: ...


@dataclass(frozen=True, slots=True)
class Checkpoint:
    watermark: datetime | None = None
    resume_cursor: str | None = None
    run_max: datetime | None = None
    last_rows_in: int = 0


class CheckpointStore(Protocol):
    def load(self) -> Checkpoint: ...

    def save(self, checkpoint: Checkpoint) -> None: ...


class FileCheckpointStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    def load(self) -> Checkpoint:
        if not self._path.exists():
            return Checkpoint()
        data = json.loads(self._path.read_text(encoding="utf-8"))
        return Checkpoint(
            watermark=_instant(data.get("watermark")),
            resume_cursor=data.get("resume_cursor"),
            run_max=_instant(data.get("run_max")),
            last_rows_in=int(data.get("last_rows_in", 0)),
        )

    def save(self, checkpoint: Checkpoint) -> None:
        staged = self._path.with_suffix(".tmp")
        staged.write_text(
            json.dumps(asdict(checkpoint), default=datetime.isoformat), encoding="utf-8"
        )
        staged.replace(self._path)


def _instant(value: str | None) -> datetime | None:
    return None if value is None else datetime.fromisoformat(value)


@dataclass(frozen=True, slots=True)
class Policy:
    lookback: timedelta
    max_reject_ratio: float
    min_rejects: int
    deadline: float


@dataclass(slots=True)
class Stats:
    pages: int = 0
    rows_in: int = 0
    loaded: int = 0
    rejected: int = 0
    unknown_statuses: Counter[str] = field(default_factory=Counter)

    def enforce(self, policy: Policy, total: int) -> None:
        if self.rejected >= policy.min_rejects and self.rejected > policy.max_reject_ratio * total:
            raise ContractError(f"{self.rejected} of {total} rows rejected")


def latest(*instants: datetime | None) -> datetime | None:
    present = [instant for instant in instants if instant is not None]
    return max(present) if present else None


def load(
    source: Source,
    sink: OrderSink,
    store: CheckpointStore,
    policy: Policy,
    clock: Callable[[], float],
) -> tuple[Exit, Stats]:
    stats = Stats()
    state = store.load()
    since = None if state.watermark is None else state.watermark - policy.lookback
    cursor = state.resume_cursor
    run_max = latest(state.watermark, state.run_max)
    try:
        while True:
            if clock() >= policy.deadline:
                log.warning("deadline reached, resume cursor kept", extra={"ctx": asdict(stats)})
                return Exit.PARTIAL, stats
            page = parse_page(source.page(since, cursor))
            stats.pages += 1
            stats.rows_in += len(page.orders) + len(page.rejects)
            stats.rejected += len(page.rejects)
            stats.unknown_statuses.update(page.unknown_statuses)
            finished = page.next_cursor is None
            total = stats.rows_in if finished else max(stats.rows_in, state.last_rows_in)
            stats.enforce(policy, total)
            sink.upsert(page.orders)
            stats.loaded += len(page.orders)
            run_max = latest(run_max, *(order.updated_at for order in page.orders))
            if finished:
                store.save(Checkpoint(watermark=run_max, last_rows_in=stats.rows_in))
                log.info("run complete", extra={"ctx": asdict(stats)})
                return Exit.OK, stats
            cursor = page.next_cursor
            store.save(Checkpoint(state.watermark, cursor, run_max, state.last_rows_in))
    except TransientError:
        log.warning("transient source failure, resume cursor kept", extra={"ctx": asdict(stats)})
        return Exit.RETRY, stats
    except ContractError:
        log.exception("contract broken, do not retry", extra={"ctx": asdict(stats)})
        return Exit.FATAL, stats
