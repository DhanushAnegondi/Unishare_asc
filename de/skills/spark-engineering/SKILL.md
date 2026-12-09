---
name: spark-engineering
description: Spark jobs that stay correct under retry, skew and reruns: partitioning, joins, JDBC, overwrite. Use when writing or tuning a Spark job.
---
# Spark engineering

Decides how a Spark job keeps its output exact under task retry, reruns and skew, and what it spends on shuffle. File size and partition-count targets: `de-design-principles`. Proving old equals new after a refactor: `pipeline-change`.

## Refuse
- `.cache()` as a correctness barrier: an evicted block recomputes from a source that may have moved. Lifts when the cache is only a speed-up; two outputs that must agree read a `localCheckpoint()` or a written table.
- A database lookup per record inside a function. Lifts when the lookup cannot be read as a DataFrame; then one batched query per partition.
- `foreachPartition` to an API without an idempotency key from the row: a retried task resends its whole partition. Lifts when the API dedups on that key.
- A retry wrapper around a read: the scheduler already retries tasks, the wrapper reruns the job. Lifts for a catalog call that fails before any task starts.

## Rules
1. Nothing that feeds a shuffle or a sink may differ between task attempts: `rand()` salts, `uuid()`, `monotonically_increasing_id`, clock reads, `limit` without an order, `first` or `row_number` over a non-total order. A recomputed partition disagrees with the one already shuffled; rows double or vanish with no error. With tied `updated_at`, `row_number` picked another row for 91 of 200 orders once input order and shuffle partitions changed; ordering by `ingest_seq` too made it 0. Salt with `pmod(xxhash64(<unique column>), k)`. Check: two runs on shuffled input with other `spark.sql.shuffle.partitions`, diffed by key.
2. Dedup, then validate, when the output promises the latest version: dropping invalid rows first promotes the stale version (an order whose latest version is a refund came out at its older amount). Flip: the promise is the last valid state; filter first and count the hidden newer rows. State the promise in the reply. Check: a fixture whose latest version is invalid.
3. File reads relax the schema to nullable: a JSON read with `order_id` declared not-null kept a null key and reported `nullable=True`. Enforce keys with a filter that counts rejects. `createDataFrame` with that schema raises on a null key, so the null-key fixture comes from a file.
4. After a to-one join, row count and summed measure are unchanged: one duplicated customer key turned 100 rows and 1,000 into 105 and 1,050, no error. `checked_to_one_join` raises on it. Flip: a join meant to fan out asserts its expected multiplier.
5. Session time zone and ANSI are set in the job and logged with `spark.conf.get` at start, not only in tests. ANSI is off on 3.4: `int` max + 1 wrapped to -2,147,483,648 and a too-wide decimal cast returned NULL; with ANSI on it raised. `to_date` of 23:30 at -05:00 is 11-29 in UTC and 11-28 in New York.
6. An interval rerun leaves the table as one clean run would: static overwrite with `partitionBy` deletes every partition; dynamic overwrite replaces only partitions present in the output, so a day whose rows vanished upstream keeps its stale rows. Overwrite by an explicit predicate over the interval (`replaceWhere`, `overwrite(condition)`), or delete and append in one table transaction. Check: a rerun test with a day that lost all rows.
7. Mutable entities are not partitioned by update time: each update moves the row to another partition, and a merge on the key prunes nothing. Partition by an immutable date.
8. A failed JDBC write job keeps the partitions that committed: 10 or 20 of 4,020 rows stayed after one task failed, by which tasks finished first. A task retry rolls back its own partition; speculation and job retry do not. Write to staging, then one transaction into the target, `spark.speculation=false`.
9. JDBC bounds set the stride and filter nothing: bounds 1 to 1,000 over 4 tasks put the 10 ids above 1,000 into the last task; min and max bounds over gappy ids put 990 of 1,000 rows into task 0. Split on an immutable, evenly spread column, or pass `predicates` from quantiles or `mod(id, n)`. Size `fetchsize` x row bytes from executor memory per core.
10. Repartitioning by a low-cardinality column puts a whole value in one task: `repartition(8, "order_date")` on one day sent 100,000 rows to 1 task. Use `repartition(n)`, a salted key, or the SQL hint `/*+ REBALANCE(order_date) */`, which split it into 2 tasks of 50,000 at a 64 KB advisory size. Both DataFrame `hint("rebalance", ...)` forms, a string and a Column, fail on 3.4.0. Check: `rows_per_task` on the write stage.
11. Shuffle partitions = the stage's shuffle-write bytes / target partition size. `coalescePartitions.parallelismFirst`, on by default, ignores the advisory size and splits to the core count: 400,000 rows under the 64 MB advisory ran as 2 tasks on 2 cores, and as 1 with it off. Read the task count, not the setting.
12. The planner keeps a filtered file scan at the file size: one row of a 15,688,890 B JSON file stayed over the 10 MB threshold and planned sort-merge. Adaptive execution then broadcast it, but only after the 3,000,000-row side had been shuffled. Hint the side whose measured exchange is small. Flip: AQE off leaves sort-merge for good. Check: the final plan after an action.
13. Skew is the slowest task's excess over the median task in the stage timeline, times the idle cores. Fix it at the key (split null and default keys, salt) before reaching for a setting.
14. Row-at-a-time Python functions: the plan holds no `BatchEvalPython`; a `pandas_udf` shows as `ArrowEvalPython` and is allowed. Check: `python_udf_nodes(df)`.
15. Counts come from the pass that makes the output: `observe` on the write, or with no write one aggregate over an outcome column. Each `count()` is another job over the source: 2 counts ran 4 jobs, one aggregate 2. Check: jobs in the run's job group.

## Forks to measure
- Rebalance, `repartition(n)` or salt for a skewed write: max and median rows per task, files written; tie to `repartition(n)`.
- Broadcast or sort-merge join: shuffle bytes and stage time on one real day; tie to the unhinted plan.
- MERGE or interval overwrite: bytes rewritten per run at today's and 10x history; tie to overwrite.
Protocol: `pipeline-change`.

## Checklist
- [ ] Rerun on shuffled input with other shuffle partitions: zero keys differ
- [ ] Fixtures from a file read: an invalid latest version, a null key
- [ ] Every to-one join through a row and measure check
- [ ] Job logs `spark.version`, session time zone and ANSI at start
- [ ] Interval overwrite by predicate; a rerun test with a day that lost all rows
- [ ] JDBC: immutable split column, `rows_per_task` of the read, staging then one transaction, speculation off
- [ ] Write stage `rows_per_task` max against median, recorded; `python_udf_nodes`: no `BatchEvalPython`
- [ ] Counts: jobs in the job group, none beyond the output's pass
- [ ] Each guard's test run red with the guard removed; failing test named in the reply
- [ ] `grep -nE '(^|\s)#|"""' <files you wrote>` prints nothing; reasons go in the reply

## References
[Worked example](references/worked-example.md). [Failure modes](references/failure-modes.md).

```
python ${CLAUDE_SKILL_DIR}/scripts/spark_repro.py
python ${CLAUDE_SKILL_DIR}/scripts/spark_repro.py repartition_by_day jdbc_stride
```
