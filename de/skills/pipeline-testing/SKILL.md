---
name: pipeline-testing
description: "Tests that fail for real pipeline defects: reruns, deletes, late data, ties, mutants. Use when a pipeline or SQL model needs tests."
---
# Pipeline testing

Decides which tests a load needs and proves each one can fail. Rule forms and thresholds: `data-quality`. Old equals new after a refactor: `pipeline-change`. Rebuild or incremental: `de-design-principles`. Generic test mechanics: `software-testing`.

## Refuse
- A test on a mocked cursor or connection: it asserts SQL text, not rows, and passes on SQL the engine rejects. Lifts for a source with no engine to run, such as an HTTP API, where the double records requests.
- A golden file of a whole table: every intended change rewrites it and the diff is approved unread. Lifts when the byte layout is the contract, such as an export file spec.
- A volume test when the plan did not change. Lifts when a join, partition key or incremental predicate changed, which shows as a different plan.
- A fault-injection flag in the production signature (`load_day(conn, day, fail_after=...)`). Wrap the connection in a test proxy that forwards every attribute it does not fault (`__getattr__`): a proxy holding only the methods today's code calls fails the first refactor that adds `rollback`. Never lifts.
- `xfail` on, or an expected row copied from, a defect the shipped code has: the refactor then keeps the bug. The test stays red and the reply names the defect with its failure. Lifts when the owner rules the behaviour is the contract.
- Comment lines or docstrings in tests: the contract goes in the scenario matrix and the reply, a row's reason in its fixture name.

## Rules
1. Fill `assets/templates/scenario-matrix.md` before any test: write form (replace the interval, merge by key, append), interval bounds and which is inclusive, version order down to the last tie-break column, delete handling, grain, load-time columns. Write expected rows as literals derived from it: rows produced by calling the loader assert its bug. Predict the diff before the run; a surprise is a finding. Check: expected rows are literals reachable from an `assert`.
2. Rerun the same interval twice, and once after a commit whose acknowledgement was lost (a proxy whose `commit` commits, then raises). Compare the whole table as a multiset: a set hides a doubled batch. Leave load-time columns out by name in the select list, never by loosening equality. An append, or a delete keyed on a run log committed in a second transaction, doubles the interval on that retry.
3. Incremental over N intervals equals a clean build: backfill one interval, then empty the table, rebuild every interval and compare. With a lookback the test names the neighbouring intervals allowed to change; without one, any change outside the interval fails.
4. Deletes and corrections propagate per write form: a tombstone arriving in a later run removes the published row. Filtering tombstones before ranking resurrects the previous version. A history table asserts four invariants: no overlap, no gap, one current row per key, closed rows never change.
5. Total order: load the same input forward and reversed, two versions 1 microsecond apart, and a tie on the order key. A tie resolved by physical order passes in one load order and fails in the other. A MySQL `datetime` without `(6)` rounds 23:59:59.7 into the next day.
6. Boundary rows sit on both interval bounds (the lower bound, the last microsecond, the upper bound) and on every validity edge of a joined history. A text timestamp compares as text: `'2026-11-02 00:00:00.000000' > '2026-11-02 00:00:00'`, so bound rows come in every format the column admits, with and without a fraction. Every backfill fixture holds at least two partitions; the untouched one is compared including its load-time column, because it must not be rewritten.
7. Two runs of one interval at once: start the second while the first holds its transaction, then let the first commit; the final table equals one run. On Postgres read committed the second delete never sees the first run's uncommitted inserts, so only a primary key stops both commits doubling the interval. MySQL's locking delete waits and then replaces.
8. Type and enum widening is not a pass: assert the unknown bucket (the `coalesce` default) and a value that fits only the wide type. 3,000,000,000 is over the 32-bit maximum of 2,147,483,647: SQLite stores it in an `int` column, Postgres refuses it, MySQL refuses it under strict `sql_mode` and without it stores 2,147,483,647 with a warning.
9. Engine behaviour (upsert, NULL, collation, zone, decimal, publish atomicity) is tested on the engine production runs, with production's session settings copied into the fixture and asserted by a test: Postgres `timezone` and isolation, MySQL `time_zone`, `sql_mode` and isolation. `truncate` commits implicitly on MySQL and rolls back on Postgres, so truncate-and-reload is atomic only on Postgres.
10. Mutate the SQL by operator class with `scripts/mutate.py`: `>=` to `>`, `asc` to `desc`, `and` to `or`, a dropped join column, a changed `coalesce` default, a dropped tie-break, inner to left join, plus literal edits for the write path. The baseline is green first; a mutant is killed only by a test failure (pytest exit 1). Exit 2 is a collection error and exit 5 means no tests ran: neither is a kill. A survivor is a missing fixture, or an equivalent mutant recorded with the reason: equivalent means no value the column type admits tells them apart, not the documented format. Shipped code red on the contract: run `mutate.py` on a corrected copy outside the deliverable.
11. Every join gets a fan-out fixture (one key under two parents, such as one account id in two tenants) and an invariant that holds whatever the expected rows are: one row per grain key, totals conserved across the join.
12. Test the gate: plant one violation (a second row for one key) and see the constraint or publish gate refuse it.
13. Performance: plan shape and rows or bytes scanned are exact assertions. Runtime compares to the baseline median plus three median absolute deviations over five runs: three deviations is about two standard deviations of a normal spread, and the median of five survives two outliers.
14. Suite budget: the fast tier (SQLite, in process) runs on every change and its wall time is recorded (`pytest -k sqlite`); a test only the engine tier kills moves to the engine tier, selected by fixture id (`-k postgres`), which skips with "not run" when its DSN is unset. A skip is reported, never counted as a pass.

## Forks to measure
- Container fixture scope: tables created per test, or created once per session and emptied per test (`ORDERS_FACT_TABLES=per_test` in the asset). Metric: container-tier wall time and any test that passes alone and fails in the suite. Tie keeps per-test tables.
- Fast tier: which mutants the SQLite tier kills against the production-engine tier. Metric: mutants killed per tier from `mutate.py`. A mutant only the engine tier kills keeps that test in the engine tier.

## Checklist
- [ ] Delete contract and write form stated; expected rows are literals
- [ ] Rerun, lost-ack retry and incremental-equals-clean-build tests compare multisets without load-time columns
- [ ] Tombstone test per write form; history tables assert the four invariants
- [ ] Forward and reversed load, 1 microsecond versions, a tie, rows on both bounds and validity edges
- [ ] Backfill fixture with an untouched partition; two concurrent runs end as one run
- [ ] Unknown bucket and a wide-type value asserted; fan-out fixture per join
- [ ] Session settings copied from production and asserted; engine tier ran on Postgres and MySQL
- [ ] `mutate.py` output attached: green baseline, every survivor explained
- [ ] Skips and "not run" counts reported next to passes; each test red on the shipped code quoted with its defect
- [ ] `grep -nE '^\s*(#|""")' <files you wrote>` prints nothing

## References
- [Worked example](references/worked-example.md): the `assets/orders_fact/` suite on SQLite, Postgres and MySQL, with its mutation run.
- [Failure modes](references/failure-modes.md): each row with its repro.
- Scenario plan: [assets/templates/scenario-matrix.md](assets/templates/scenario-matrix.md).
