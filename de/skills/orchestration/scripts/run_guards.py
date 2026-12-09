from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path


def backoff_minutes(retries: int, base: float, cap: float, spread: float) -> list[float]:
    return [min(base * 2**attempt * spread, cap) for attempt in range(retries)]


def clock_minutes(text: str) -> int:
    moment = datetime.strptime(text, "%H:%M")
    return moment.hour * 60 + moment.minute


def run_budget(spec: dict) -> dict[str, object]:
    task_worst = [
        (task["retries"] + 1) * task["timeout_min"]
        + sum(backoff_minutes(task["retries"], task["backoff_min"], task["backoff_cap_min"], task["backoff_spread"]))
        for task in spec["tasks"]
    ]
    worst = spec["sensor_timeout_min"] + sum(task_worst)
    start, deadline = clock_minutes(spec["start"]), clock_minutes(spec["deadline"])
    window = (deadline - start) % (24 * 60) - spec["publish_min"]
    run_timeout = spec["run_timeout_min"]
    problems = []
    if worst > run_timeout:
        problems.append(f"worst case {worst:g} min exceeds run timeout {run_timeout:g} min")
    if spec["sensor_timeout_min"] > run_timeout:
        problems.append(f"sensor timeout {spec['sensor_timeout_min']:g} min alone exceeds run timeout {run_timeout:g} min")
    if run_timeout > window:
        problems.append(f"run timeout {run_timeout:g} min exceeds the {window:g} min between start and deadline minus publish")
    return {"task_worst_min": task_worst, "worst_case_min": worst, "window_min": window, "problems": problems}


def missing_intervals(first: date, last: date, done: set[str]) -> list[str]:
    days = (first + timedelta(days=n) for n in range((last - first).days + 1))
    return [key for key in (f"dt={day:%Y-%m-%d}" for day in days) if key not in done]


def aligned_partitions(events: dict[str, set[str]], done: set[str]) -> tuple[set[str], set[str]]:
    sides = list(events.values())
    if not sides:
        return set(), set()
    on_every_side = set.intersection(*sides)
    return on_every_side - done, set.union(*sides) - on_every_side - done


def job_key(dag_id: str, task_id: str, interval_key: str) -> str:
    return f"{dag_id}/{task_id}/{interval_key}"


def submit_once(key: str, find_running: Callable[[str], str | None], submit: Callable[[str], str]) -> str:
    return find_running(key) or submit(key)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run budget and interval gap checks.")
    commands = parser.add_subparsers(dest="command", required=True)
    budget = commands.add_parser("budget")
    budget.add_argument("spec", type=Path)
    gaps = commands.add_parser("gaps")
    gaps.add_argument("first", type=date.fromisoformat)
    gaps.add_argument("last", type=date.fromisoformat)
    gaps.add_argument("--warehouse", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "budget":
        report = run_budget(json.loads(args.spec.read_text(encoding="utf-8")))
        print(json.dumps(report))
        return 1 if report["problems"] else 0
    runs = args.warehouse / "_runs"
    missing = missing_intervals(args.first, args.last, {p.name for p in runs.iterdir()} if runs.exists() else set())
    print("\n".join(missing))
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
