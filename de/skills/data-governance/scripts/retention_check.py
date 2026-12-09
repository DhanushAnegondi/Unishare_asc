import argparse
import json
import re
import sqlite3
import sys
from contextlib import closing
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


@dataclass
class Row:
    store: str
    oldest: date | None
    age_days: int | None
    retention_days: int | None
    problems: list = field(default_factory=list)


def oldest(store, base):
    if "db" in store:
        with closing(sqlite3.connect(base / store["db"])) as db:
            value = db.execute(store["oldest"]).fetchone()[0]
        return (date.fromisoformat(str(value)[:10]) if value else None), 0
    paths = list(base.glob(store["files"]))
    days = [date.fromisoformat(m.group()) for p in paths if (m := DAY.search(p.name))]
    return min(days, default=None), len(paths) - len(days)


def report(policy, base, today):
    bound = policy["erasure_deadline_days"] - policy["erasure_job_lag_days"]
    window = policy["recovery_window_days"]
    rows = []
    if bound < window:
        rows.append(Row("policy", None, None, None, [f"erasure bound {bound} d is shorter than recovery window {window} d: owner decides"]))
    for store in policy["stores"]:
        limit = store["retention_days"]
        first, undated = oldest(store, base)
        age = (today - first).days if first else None
        row = Row(store["name"], first, age, limit)
        if undated:
            row.problems.append(f"{undated} files with no date in the name: cannot age")
        if first is not None and age > limit:
            row.problems.append(f"oldest {first} is {age} d old, limit {limit} d")
        if not store.get("erased_in_place", True) and limit > bound:
            row.problems.append(f"retention {limit} d outlives erasure deadline minus job lag, {bound} d")
        if store.get("restored_from", False) and limit < window:
            row.problems.append(f"retention {limit} d is shorter than recovery window {window} d")
        rows.append(row)
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("policy", type=Path)
    parser.add_argument("--base", type=Path)
    parser.add_argument("--today", type=date.fromisoformat, default=date.today())
    args = parser.parse_args(argv)
    policy = json.loads(args.policy.read_text(encoding="utf-8"))
    rows = report(policy, args.base or args.policy.parent, args.today)
    print(f"{'store':<16}{'oldest':<12}{'age_d':>6}{'limit_d':>8}  verdict")
    for row in rows:
        verdict = "; ".join(row.problems) or "ok"
        print(f"{row.store:<16}{str(row.oldest or '-'):<12}{str('-' if row.age_days is None else row.age_days):>6}{str(row.retention_days or '-'):>8}  {verdict}")
    return 1 if any(row.problems for row in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
