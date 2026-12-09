from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import random
import sys
import tempfile
from collections import Counter, defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo

FIELDS = ("order_id", "customer_id", "amount_cents", "created_at", "updated_at")
UTC = timezone.utc
Row = dict[str, str]


class TargetBusy(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Interval:
    start: datetime
    end: datetime
    zone: tzinfo = UTC

    def __post_init__(self) -> None:
        if self.start.tzinfo is None or self.end.tzinfo is None:
            raise ValueError("interval bounds must be timezone-aware")
        if self.end <= self.start:
            raise ValueError(f"empty data interval {self.start.isoformat()} .. {self.end.isoformat()}")

    @classmethod
    def business_day(cls, day: date, zone: tzinfo) -> Interval:
        start = datetime.combine(day, time(0), zone)
        end = datetime.combine(day + timedelta(days=1), time(0), zone)
        return cls(start.astimezone(UTC), end.astimezone(UTC), zone)

    def local_days(self) -> list[date]:
        first, last = self.start.astimezone(self.zone), self.end.astimezone(self.zone)
        days, day = [], first.date()
        while datetime.combine(day, time(0), self.zone) < last:
            days.append(day)
            day += timedelta(days=1)
        return days

    @property
    def key(self) -> str:
        first, last = self.start.astimezone(self.zone), self.end.astimezone(self.zone)
        if first.time() == last.time() == time(0) and last.date() - first.date() == timedelta(days=1):
            return f"dt={first:%Y-%m-%d}"
        return f"start={self.start.astimezone(UTC):%Y%m%dT%H%M%S}Z_end={self.end.astimezone(UTC):%Y%m%dT%H%M%S}Z"


def parse_instant(text: str) -> datetime:
    moment = datetime.fromisoformat(text)
    if moment.tzinfo is None:
        raise ValueError(f"timestamp without an offset: {text}")
    return moment.astimezone(UTC)


def normalise(row: dict[str, object]) -> Row:
    return {field: str(row[field]) for field in FIELDS}


def read_arrivals(export_root: Path, interval: Interval) -> list[Row]:
    rows: list[Row] = []
    for day in interval.local_days():
        with (export_root / f"{day:%Y-%m-%d}" / "orders.jsonl").open(encoding="utf-8") as handle:
            rows.extend(normalise(json.loads(line)) for line in handle if line.strip())
    return rows


def partition_day(row: Row, zone: tzinfo, clock: str = "created_at") -> date:
    return parse_instant(row[clock]).astimezone(zone).date()


def raw_arrivals(export_root: Path) -> Iterator[tuple[date, Row]]:
    for folder in sorted(p for p in export_root.iterdir() if p.is_dir()):
        with (folder / "orders.jsonl").open(encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    yield date.fromisoformat(folder.name), {key: str(value) for key, value in json.loads(line).items()}


def latest_per_order(rows: list[Row]) -> list[Row]:
    best: dict[str, tuple[tuple[datetime, str], Row]] = {}
    for row in rows:
        rank = (parse_instant(row["updated_at"]), json.dumps(row, sort_keys=True))
        if row["order_id"] not in best or rank > best[row["order_id"]][0]:
            best[row["order_id"]] = (rank, row)
    return [best[order_id][1] for order_id in sorted(best)]


def to_csv(rows: list[Row]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(FIELDS)
    writer.writerows([row[field] for field in FIELDS] for row in rows)
    return buffer.getvalue()


def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def publish(partition: Path, text: str, versions: Path) -> None:
    data, live = text.encode("utf-8"), partition / "part-0.csv"
    if live.exists() and live.read_bytes() != data:
        prior = live.read_bytes()
        atomic_write(versions / f"part-{hashlib.sha256(prior).hexdigest()[:16]}.csv", prior)
    atomic_write(live, data)


def read_partition_text(partition: Path) -> str:
    live = partition / "part-0.csv"
    return live.read_text(encoding="utf-8") if live.exists() else ""


def read_partition(partition: Path) -> list[Row]:
    return list(csv.DictReader(io.StringIO(read_partition_text(partition))))


@contextmanager
def target_lock(partition: Path, holder: str) -> Iterator[None]:
    partition.mkdir(parents=True, exist_ok=True)
    lock = partition / "_lock"
    try:
        handle = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise TargetBusy(f"{partition.name} is held by {lock.read_text(encoding='utf-8')}") from None
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        out.write(holder)
    try:
        yield
    finally:
        lock.unlink()


def run_interval(interval: Interval, export_root: Path, warehouse_root: Path) -> dict[str, object]:
    arrived = read_arrivals(export_root, interval)
    by_day: dict[date, list[Row]] = defaultdict(list)
    for row in arrived:
        by_day[partition_day(row, interval.zone)].append(row)
    touched: dict[str, int] = {}
    written = rejected = 0
    for day in sorted(by_day):
        partition = warehouse_root / "orders" / f"dt={day:%Y-%m-%d}"
        with target_lock(partition, interval.key):
            rows = latest_per_order(read_partition(partition) + by_day[day])
            publish(partition, to_csv(rows), warehouse_root / "_versions" / partition.name)
        stored = {id(row) for row in rows}
        kept = sum(id(row) in stored for row in by_day[day])
        written += kept
        rejected += len(by_day[day]) - kept
        touched[partition.name] = len(by_day[day])
    if written + rejected != len(arrived):
        raise ValueError(f"{interval.key}: {len(arrived)} rows read, {written} written, {rejected} rejected")
    reference = {"interval": interval.key, "partitions": touched, "rows_read": len(arrived),
                 "rows_rejected": rejected, "rows_written": written}
    atomic_write(warehouse_root / "_runs" / interval.key, (json.dumps(reference, sort_keys=True) + "\n").encode("utf-8"))
    return reference


def completed_keys(warehouse_root: Path) -> set[str]:
    runs = warehouse_root / "_runs"
    return {path.name for path in runs.iterdir()} if runs.exists() else set()


def arrival_lag_days(export_root: Path, zone: tzinfo, clock: str = "created_at") -> dict[int, int]:
    lags: Counter[int] = Counter()
    for arrival, row in raw_arrivals(export_root):
        lags[(arrival - partition_day(row, zone, clock)).days] += 1
    return dict(sorted(lags.items()))


def reconcile(export_root: Path, warehouse_root: Path, zone: tzinfo, clock: str = "created_at") -> dict[str, dict[str, object]]:
    wanted: dict[date, list[Row]] = defaultdict(list)
    for _, row in raw_arrivals(export_root):
        wanted[partition_day(row, zone, clock)].append(row)
    orders = warehouse_root / "orders"
    stored = {date.fromisoformat(p.name[3:]) for p in orders.glob("dt=*")} if orders.exists() else set()
    report: dict[str, dict[str, object]] = {}
    for day in sorted(set(wanted) | stored):
        name = f"dt={day:%Y-%m-%d}"
        want = {row["order_id"]: row for row in latest_per_order(wanted.get(day, []))}
        got = {row["order_id"]: row for row in read_partition(orders / name)}
        wrong = sorted(key for key in want.keys() & got.keys()
                       if any(got[key].get(field) != want[key].get(field) for field in ("customer_id", "amount_cents", "updated_at")))
        report[name] = {"exported": len(want), "loaded": len(got), "missing": sorted(want.keys() - got.keys()),
                        "wrong": wrong, "extra": sorted(got.keys() - want.keys())}
    return report


def fixture_exports() -> dict[str, list[dict[str, object]]]:
    rng = random.Random(20261127)
    folders: dict[str, list[dict[str, object]]] = {day: [] for day in ("2026-11-26", "2026-11-27", "2026-11-28")}
    number = 0

    def add(folder: str, customer: str, amount: int, at: str) -> None:
        nonlocal number
        number += 1
        folders[folder].append({"order_id": f"o{number:04d}", "customer_id": customer, "amount_cents": amount,
                                "created_at": at, "updated_at": at})

    for day in folders:
        base = datetime.fromisoformat(day).replace(tzinfo=UTC)
        for _ in range(100):
            add(day, f"c{rng.randrange(40):02d}", rng.randrange(100, 90_000), (base + timedelta(seconds=rng.randrange(60, 86_000))).isoformat())
    add("2026-11-27", "c99", 4200, "2026-11-26T23:58:10+00:00")
    add("2026-11-28", "c99", 4200, "2026-11-27T23:58:00+00:00")
    add("2026-11-28", "c99", 4200, "2026-11-27T23:59:30+00:00")
    add("2026-11-27", "acme, inc", 990, "2026-11-28T00:00:20+00:00")
    return folders


def write_fixture(export_root: Path) -> None:
    for day, rows in fixture_exports().items():
        atomic_write(export_root / day / "orders.jsonl", "".join(json.dumps(row) + "\n" for row in rows).encode("utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load one arrival day of order exports into partitions of the creation day.")
    parser.add_argument("command", choices=["run", "lag", "reconcile", "fixture"])
    parser.add_argument("day", nargs="?", type=date.fromisoformat)
    parser.add_argument("--exports", type=Path, required=True)
    parser.add_argument("--warehouse", type=Path)
    parser.add_argument("--zone", type=ZoneInfo, default=ZoneInfo("UTC"))
    parser.add_argument("--clock", default="created_at")
    args = parser.parse_args(argv)
    if args.command == "fixture":
        write_fixture(args.exports)
        print(json.dumps({day: len(rows) for day, rows in fixture_exports().items()}))
        return 0
    if args.command == "lag":
        print(json.dumps(arrival_lag_days(args.exports, args.zone, args.clock)))
        return 0
    if args.command == "reconcile":
        if args.warehouse is None:
            parser.error("reconcile needs --warehouse")
        report = reconcile(args.exports, args.warehouse, args.zone, args.clock)
        for name, day in report.items():
            keys = [*day["missing"], *day["wrong"], *day["extra"]]
            print(f"{name} exported {day['exported']} loaded {day['loaded']} missing {len(day['missing'])} "
                  f"wrong {len(day['wrong'])} extra {len(day['extra'])}" + (f" first {keys[:6]}" if keys else ""))
        return int(any(day["missing"] or day["wrong"] or day["extra"] for day in report.values()))
    if args.day is None or args.warehouse is None:
        parser.error("run needs a day and --warehouse")
    print(json.dumps(run_interval(Interval.business_day(args.day, args.zone), args.exports, args.warehouse), sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
