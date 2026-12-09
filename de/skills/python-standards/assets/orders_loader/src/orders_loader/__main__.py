from __future__ import annotations

import argparse
import logging
import sqlite3
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

from orders_loader.run import FileCheckpointStore, Policy, TransientError, load
from orders_loader.sinks import SQLITE, SqlOrderSink

SCHEMA = (
    "create table if not exists orders (order_id text primary key, status text not null, "
    "vendor_status text not null, amount text not null, updated_at text not null, "
    "seq integer not null)"
)


class DirectorySource:
    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def page(self, since: datetime | None, cursor: str | None) -> bytes:
        del since
        path = self._directory / f"{cursor or 'start'}.json"
        try:
            return path.read_bytes()
        except FileNotFoundError as exc:
            raise TransientError(f"page {path.name} is not there yet") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="orders_loader")
    parser.add_argument("--pages", type=Path, required=True)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--budget-seconds", type=float, default=3600.0)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    policy = Policy(
        lookback=timedelta(hours=1),
        max_reject_ratio=0.02,
        min_rejects=5,
        deadline=time.monotonic() + args.budget_seconds,
    )
    conn = sqlite3.connect(args.db)
    try:
        conn.execute(SCHEMA)
        code, _ = load(
            DirectorySource(args.pages),
            SqlOrderSink(conn, SQLITE),
            FileCheckpointStore(args.checkpoint),
            policy,
            clock=time.monotonic,
        )
    finally:
        conn.close()
    return int(code)


if __name__ == "__main__":
    sys.exit(main())
