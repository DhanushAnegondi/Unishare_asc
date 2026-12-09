import argparse
import csv
import statistics
import sys
from dataclasses import dataclass, field
from datetime import date

MIN_HISTORY_DAYS = 28
SAME_WEEKDAY_WEEKS = 4
DROP = 0.2
RATIO_BOUNDS = [round(0.50 + 0.05 * i, 2) for i in range(10)]
SIGMAS = [2.0, 2.5, 3.0]
METHODS = ["global_sigma", "trailing_mean", "weekday_median"]


@dataclass(frozen=True)
class Day:
    day: date
    value: float
    incident: bool


@dataclass
class Result:
    method: str
    param: float
    evaluable: int = 0
    false_alarms: list = field(default_factory=list)
    incidents_caught: int = 0
    incidents: int = 0
    missed_drops: list = field(default_factory=list)

    @property
    def noisy(self):
        return len(self.false_alarms) * 2 > self.evaluable


def load(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return [Day(date.fromisoformat(r["day"]), float(r["value"]), r.get("incident", "0").strip() == "1") for r in csv.DictReader(handle)]


def load_exceptions(path):
    if not path:
        return set()
    with open(path, encoding="utf-8") as handle:
        return {date.fromisoformat(line.strip()) for line in handle if line.strip()}


def baseline(method, history, today):
    clean = [d for d in history if not d.incident]
    if len(history) < MIN_HISTORY_DAYS:
        return None
    if method == "global_sigma":
        values = [d.value for d in clean]
        return (statistics.mean(values), statistics.pstdev(values)) if len(values) >= 2 else None
    if method == "trailing_mean":
        window = [d.value for d in clean if (today - d.day).days <= 7]
        return statistics.mean(window) if window else None
    same = [d.value for d in clean if d.day.weekday() == today.weekday()][-SAME_WEEKDAY_WEEKS:]
    return statistics.median(same) if len(same) == SAME_WEEKDAY_WEEKS else None


def fires(method, param, value, base):
    if method == "global_sigma":
        mean, sigma = base
        return abs(value - mean) > param * sigma
    if base <= 0:
        return value > 0
    ratio = value / base
    return ratio < param or ratio > 1 / param


def backtest(days, exceptions=frozenset(), drop=DROP):
    days = sorted(days, key=lambda d: d.day)
    results = [Result(m, p) for m in METHODS for p in (SIGMAS if m == "global_sigma" else RATIO_BOUNDS)]
    for i, today in enumerate(days):
        if today.day in exceptions:
            continue
        history = [d for d in days[:i] if d.day not in exceptions]
        for r in results:
            base = baseline(r.method, history, today.day)
            if base is None:
                continue
            r.evaluable += 1
            fired = fires(r.method, r.param, today.value, base)
            if today.incident:
                r.incidents += 1
                r.incidents_caught += fired
                continue
            if fired:
                r.false_alarms.append(today.day)
            if not fires(r.method, r.param, today.value * (1 - drop), base):
                r.missed_drops.append(today.day)
    return results


def pick(results):
    usable = [r for r in results if r.evaluable and not r.missed_drops and not r.noisy]
    if not usable:
        return None
    return min(usable, key=lambda r: (len(r.false_alarms), -METHODS.index(r.method), r.param if r.method == "global_sigma" else -r.param))


def verdict(days, exceptions, rule, today, value):
    history = [d for d in sorted(days, key=lambda d: d.day) if d.day < today and d.day not in exceptions]
    base = baseline(rule.method, history, today)
    if base is None:
        return None
    return fires(rule.method, rule.param, value, base)


def best_per_method(results):
    for method in METHODS:
        mine = [r for r in results if r.method == method and r.evaluable]
        if mine:
            yield min(mine, key=lambda r: (len(r.missed_drops), len(r.false_alarms), r.param))


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("history", help="CSV with day,value,incident")
    parser.add_argument("--exceptions", help="file of calendar exception dates, one per line")
    parser.add_argument("--drop", type=float, default=DROP)
    parser.add_argument("--today")
    parser.add_argument("--value", type=float)
    args = parser.parse_args(argv)
    if args.today and args.value is None:
        raise ValueError("--today needs --value")
    days, exceptions = load(args.history), load_exceptions(args.exceptions)
    results = backtest(days, exceptions, args.drop)
    print(f"{'method':15} {'param':>5} {'days':>5} {'false_alarms':>12} {'incidents':>9} {'missed_drops':>12}  alarm days")
    for r in best_per_method(results):
        alarms = " ".join(d.isoformat() for d in r.false_alarms)
        print(f"{r.method:15} {r.param:>5} {r.evaluable:>5} {len(r.false_alarms):>12} {r.incidents_caught:>4}/{r.incidents:<4} {len(r.missed_drops):>12}  {alarms}")
    rule = pick(results)
    if rule is None:
        print("pick: none catches every planted drop without firing on most days; history too short or too noisy, keep the check non-blocking")
        return 2
    print(f"pick: {rule.method} {rule.param}, {len(rule.false_alarms)} false alarms, 0 of {rule.evaluable - rule.incidents} planted {args.drop:.0%} drops missed")
    if args.today:
        fired = verdict(days, exceptions, rule, date.fromisoformat(args.today), args.value)
        print(f"{args.today} value {args.value:g}: {'not enough history' if fired is None else 'FIRES' if fired else 'quiet'}")
        return 1 if fired else 0
    return 0


if __name__ == "__main__":
    try:
        code = main()
    except Exception as error:
        print(f"error: {error}", file=sys.stderr)
        code = 3
    sys.exit(code)
