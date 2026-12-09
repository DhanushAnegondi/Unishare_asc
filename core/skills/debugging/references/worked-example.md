# Worked example: a daily rollup that fails only in CI

Applies [SKILL.md](../SKILL.md) to a throwaway repo built for this file: `src/rollup.py` counts events per UTC day, `tests/test_rollup.py` checks that an event at 23:30 UTC and one at 00:10 UTC land on two days. Every command and output below was run in the session that wrote this file (Python 3.13, git 2.43, Linux); output is trimmed, never edited.

## Report

"`test_late_evening_utc_event_stays_on_its_utc_day` passes on my machine, fails in CI since last week." Eight commits since the last green CI run.

## 1. Reproduce (rule 1)

Locally it passes, so the local run is not a repro:

```
$ python3 -m pytest -q -p no:cacheprovider tests
1 passed in 0.01s
```

The CI log header shows the runner sets `TZ=America/Los_Angeles`; the container here runs UTC. Same command with the CI environment variable:

```
$ TZ=America/Los_Angeles python3 -m pytest -q -p no:cacheprovider tests
E       AssertionError: assert {'2026-11-20': 2} == {'2026-11-20'...026-11-21': 1}
E         Differing items:
E         {'2026-11-20': 2} != {'2026-11-20': 1}
1 failed in 0.01s
```

That is the smallest failing command: one env var, one test file, exit 1.

## 2. Read the whole error (rule 2)

Both events were bucketed to 2026-11-20. 00:10 UTC on the 21st is 16:10 on the 20th in Los Angeles, so the day is computed in local time somewhere. That is an observation, not yet a cause.

## 3. What changed (rule 3)

A good commit is known (the first one, CI was green), so bisect with the repro as the test:

```
$ git bisect start HEAD 564ac43
$ git bisect run env TZ=America/Los_Angeles python3 -m pytest -q -x -p no:cacheprovider tests
running 'env' 'TZ=America/Los_Angeles' 'python3' '-m' 'pytest' '-q' '-x' '-p' 'no:cacheprovider' 'tests'
[a201cc5b27e348bf98a6069d2a9c6592049ae8f5] simplify event_day
running ...
a201cc5b27e348bf98a6069d2a9c6592049ae8f5 is the first bad commit
    simplify event_day
bisect found first bad commit
$ git bisect reset
```

Three test runs instead of reading eight diffs.

## 4. Hypothesis and refuting check (rules 4 and 5)

| # | Hypothesis | Would be refuted by | Result |
|---|---|---|---|
| 1 | `a201cc5` made `event_day` use local time | `git show a201cc5 -- src/rollup.py` showing no change to the time zone handling | Not refuted: `datetime.fromtimestamp(ts, tz=timezone.utc)` became `datetime.fromtimestamp(ts)`, which uses the process time zone |

One hypothesis, confirmed by the diff and by the repro flipping at exactly that commit. No edits were made before this point.

## 5. Root cause, every instance, regression test (rules 7 and 8)

Cause: day bucketing depends on the process time zone. The class of bug is "naive local time in a UTC pipeline", so search for every instance, not only this one:

```
$ rg -n -P "fromtimestamp\((?![^)]*tz=)|datetime\.now\(\)|datetime\.utcnow\(\)|\.today\(\)" src
src/rollup.py:6:    return datetime.fromtimestamp(ts).date().isoformat()
```

One instance in this repo. Fix: restore `tz=timezone.utc`. Regression test that does not depend on the runner's zone, so it would have failed locally too:

```python
@pytest.mark.skipif(not hasattr(time, "tzset"), reason="time.tzset is POSIX only")
@pytest.mark.parametrize("zone", ["UTC", "America/Los_Angeles", "Asia/Kolkata"])
def test_day_bucket_ignores_process_time_zone(monkeypatch, zone):
    monkeypatch.setenv("TZ", zone)
    time.tzset()
    try:
        assert daily_counts([1795217400, 1795219800]) == {"2026-11-20": 1, "2026-11-21": 1}
    finally:
        monkeypatch.undo()
        time.tzset()
```

```
$ python3 -m pytest -q -p no:cacheprovider tests          # before the fix, no TZ set
FAILED tests/test_rollup.py::test_day_bucket_ignores_process_time_zone[America/Los_Angeles]
FAILED tests/test_rollup.py::test_day_bucket_ignores_process_time_zone[Asia/Kolkata]
2 failed, 2 passed in 0.02s
$ python3 -m pytest -q -p no:cacheprovider tests          # after the fix
4 passed in 0.01s
$ TZ=America/Los_Angeles python3 -m pytest -q -p no:cacheprovider tests
4 passed in 0.01s
```

The new test fails before the fix even on the UTC container, which the original test did not. Both results go in the PR.

## 6. PR text (rule 10)

```
Cause: a201cc5 dropped tz=timezone.utc from event_day; days were bucketed in the runner's time zone.
Evidence: repro with TZ=America/Los_Angeles; git bisect run names a201cc5.
Fix: restore UTC; no other naive-time call in src (rg pattern in the PR).
Regression: test_day_bucket_ignores_process_time_zone, failing on a201cc5 for 2 of 3 zones, passing after.
Blast radius: event_day callers only (daily_counts); historical rows written since a201cc5 in a non-UTC
environment need a recount for the affected days.
```

Not done here: the historical recount, because this repo has no table. In a real pipeline that row of the blast radius is the larger part of the fix.
