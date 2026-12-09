# Worked example: fifteen Spark failure cases, run

PySpark 3.4.0, `local[2]`, driver memory 1 GB, shuffle partitions 4, session time zone UTC, Spark UI off. JDBC cases use the embedded Derby driver that ships in `pyspark/jars`, in memory. One JVM ran all cases:

```
python scripts/spark_repro.py
```

Each line below is the case's printed JSON, reduced to the numbers the rules quote. `tests/de/test_spark_engineering.py` asserts the same values.

## Correctness

| Case | Unsafe arm | Safe arm | Rule |
|---|---|---|---|
| `unordered_window` | `row_number` over tied `updated_at`: 91 of 200 orders picked another row when input order and shuffle partitions changed (2 against 7) | ordered by `updated_at`, then `ingest_seq`: 0 of 200 | 1 |
| `clean_order` | validate, then dedup: `o-1` came out at version 1, 5,000 cents, though its latest version is a -500 refund | dedup, then validate: `o-1` rejected, `o-2` kept at 700 | 2 |
| `nullable_relaxed` | schema declares `order_id` not null; the JSON read reports `nullable=True` and returns 1 null key | a filter on the key rejected that 1 row; `createDataFrame` with the same schema raised `field order_id: This field is not nullable, but got None` | 3 |
| `fan_out` | dimension with `c-3` twice: 100 rows and 1,000 became 105 and 1,050 | `checked_to_one_join` raised `rows 100 -> 105, amount 1000 -> 1050` | 4 |
| `ansi_off` | ANSI default `false`: `int` max + 1 returned -2,147,483,648, a 12-digit value cast to `decimal(10, 2)` returned NULL | ANSI on: `ArithmeticException` | 5 |
| `session_tz` | `to_date('2026-11-28T23:30:00-05:00')` is 2026-11-28 in `America/New_York` | 2026-11-29 in UTC | 5 |
| `jdbc_partial_write` | three partitions appended to a Derby table, the third with a null in a not-null column: the job failed and 10 or 20 of 4,020 rows stayed, by which of the two committed tasks had finished (20 in the first 6 runs) | not run: staging table then one transaction | 8 |

## Layout and cost

| Case | Measured | Rule |
|---|---|---|
| `jdbc_stride` | ids 1 to 1,000 plus 10 ids above 5,000, bounds 1 to 1,000, 4 partitions: tasks held 251, 249, 249, 261; all 10 ids above the bound went to the last task. 990 ids from 1 plus 10 near 10^9, min and max as bounds: 990 rows in task 0, 10 in task 3 | 9 |
| `repartition_by_day` | 100,000 rows of one day: `repartition(8, "order_date")` sent all 100,000 to 1 task; `repartition(8)` gave 8 x 12,500; salting with `pmod(xxhash64(id), 8)` gave 5 tasks, largest 25,145; the SQL hint `/*+ REBALANCE(order_date) */` at a 64 KB advisory size gave 2 x 50,000 | 10 |
| `repartition_by_day` | `hint("rebalance", "order_date")`: `REBALANCE Hint parameter should include columns, but order_date found.`; `hint("rebalance", F.col("order_date"))`: `[DISALLOWED_TYPE_FOR_CONTAINER] ... got Column` | 10 |
| `coalesce_advisory` | 400,000 rows repartitioned by a 1,000-value key, 200 shuffle partitions, advisory 64 MB: 2 tasks with `parallelismFirst=true`, 1 with `false` | 11 |
| `broadcast_estimate` | 200,000-row JSON file of 15,688,890 B filtered to 1 row: the optimized plan's `sizeInBytes` stayed 15,688,890, over the 10,485,760 B threshold | 12 |
| `broadcast_final_plan` | the same 1-row side joined to 3,000,000 rows, filtered on `name`: AQE on gave `BroadcastHashJoin` with an `Exchange hashpartitioning` already under the large side; AQE off gave `SortMergeJoin` with both sides exchanged | 12 |
| `count_jobs` | 500 rows, 39 rejected: `count()` twice ran 4 jobs; one aggregate over an outcome column ran 2 jobs and returned the same 500 and 39 | 15 |
| `python_udf_plan` | row `udf`: 1 `BatchEvalPython`, 0 `ArrowEvalPython`; `pandas_udf`: 0 and 1 | 14 |
| `observe` | 1,000 rows, 7 null keys, counted through `observe` on a `noop` write: 1 job | 15 |

`rows_per_task` aggregates a hash of every column, so the optimizer cannot prune the payload out of the shuffle it measures. Counting the partition id alone moved only the key and gave 1 task in both `coalesce_advisory` arms.

## Not run here

| Rule | Why |
|---|---|
| 6, interval overwrite | file writes do not run on this machine; static and dynamic partition overwrite stay asserted |
| 7, mutable entity partitioned by update time | needs a table format with MERGE; asserted |
| 8, speculation and job retry duplicates | needs a cluster with speculative tasks; asserted. The partial write above ran |
| 13, skew in the stage timeline | needs the Spark UI and a real stage; the `rows_per_task` spread above is the local proxy |
