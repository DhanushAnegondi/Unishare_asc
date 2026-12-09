# Debugging playbooks

Commands per variant for [SKILL.md](../SKILL.md). Each playbook ends at the first wrong place; from there rules 5 to 8 apply.

## Bisect a regression

```bash
git bisect start <bad-sha> <good-sha>
git bisect run sh -c 'pytest -q -x tests/test_orders.py::test_totals'   # exit 0 good, 125 skip, 1-127 bad
git bisect log > bisect.log        # keep for the PR
git bisect reset
```

When a commit in the range does not build, the script exits 125 for it (`|| exit 125` after the build step) so bisect skips it. When the bug is in data, not code, bisect the input instead: halve the rows or the date range until the smallest failing input remains.

## Narrow a stack trace in a large codebase

1. Find the first frame in your own code (`rg -n "def <function>"` to open it); library frames below it are usually correct.
2. Print the arguments at that frame with a temporary log line or `breakpoint()` and run the repro. Under pytest: `pytest -x --pdb`, or `--showlocals` to print locals in the traceback.
3. Find who built the bad argument: `rg -n "<function>\("` for callers, then halve along that call chain.
4. Python 3.11+: exception notes (`e.add_note(...)`) and `traceback.print_exception(e)` show chained causes; read `__cause__` and `__context__` both.

## Data bug: first wrong stage

```sql
-- one row per stage, same filter on every stage
select 'raw' as stage, count(*) as n, count(distinct order_id) as keys from raw.orders where order_date = date '2026-11-20'
union all select 'staged', count(*), count(distinct order_id) from staging.orders where order_date = date '2026-11-20'
union all select 'mart', count(*), count(distinct order_id) from mart.fct_orders where order_date = date '2026-11-20';
```

`n` different from `keys` is duplication at that stage; a drop between stages is a filter or an inner join losing rows. Then diff keys both ways at the first wrong stage:

```sql
select order_id from expected_orders except select order_id from mart.fct_orders;   -- missing
select order_id from mart.fct_orders except select order_id from expected_orders;   -- extra
```

MySQL before 8.0.31 has no `EXCEPT`: use `left join ... where right.key is null`. Then check, in order: grain (one row per what?), duplicate source keys, nulls in join keys (they never match), time zones (`timestamptz` versus naive timestamps; the date boundary moves with the zone), late or replayed events outside the load window.

## SQL: wrong rows or slow

- Run each CTE alone with `select count(*), count(distinct <key>) from <cte>`; the first CTE whose counts surprise you holds the bug.
- Join fan-out: `select k, count(*) from right_side group by k having count(*) > 1` before joining; an expected 1:1 join that is 1:n multiplies sums.
- Plans: Postgres `EXPLAIN (ANALYZE, BUFFERS) <query>`; look for estimated rows far from actual rows (stale stats: `ANALYZE <table>`), sequential scans on large tables, nested loops over many rows. MySQL `EXPLAIN ANALYZE <query>` (8.0.18+) or `EXPLAIN FORMAT=TREE`; check `type: ALL` and `rows`.
- `EXPLAIN ANALYZE` runs the statement: wrap writes in `begin; ... rollback;`.

## Spark

- `df.explain("formatted")`: check join strategy (`BroadcastHashJoin` versus `SortMergeJoin`), `Exchange` count, pushed filters on the scan, and whether AQE rewrote the plan (`AdaptiveSparkPlan isFinalPlan=true` after an action).
- Skew: Spark UI stage page, task duration max versus median; or `df.groupBy(key).count().orderBy(desc("count")).show(20)`. A few keys with most rows: salt the key or enable AQE skew join (`spark.sql.adaptive.skewJoin.enabled`).
- Schema drift: compare `df.schema.simpleString()` with the expected schema; Parquet files with mixed types under one path read as nulls or fail with `mergeSchema`.
- Wrong counts after a write: count `spark.read` of the output path, not the in-memory DataFrame; check `partitionOverwriteMode` (`static` overwrites the whole table).

## CI-only failure

1. Read the CI log header: image, runner OS, Python and tool versions, env vars set by the workflow.
2. Reproduce locally in the same image: `docker run --rm -it -v "$PWD":/w -w /w <image> bash`, then the exact CI commands from the workflow file, in order, from a clean checkout (`git clean -xdf` in a copy).
3. Usual causes: unpinned tool version, missing env var with a local default, time zone or locale (`TZ=UTC`, `LC_ALL=C.UTF-8`), case-sensitive file systems, Windows paths and line endings, test order, parallel workers sharing a database.

## Flaky test

Loop it: `for i in $(seq 50); do pytest -q -x tests/test_x.py::test_y || break; done`. Shuffle with pytest-randomly and record the seed. Fix the shared state, clock or ordering it depends on; a retry decorator is not a fix.
