---
name: orchestration
description: Cut tasks, intervals, retries and backfills so one interval reruns alone. Use when a DAG, schedule, sensor or backfill changes.
---
# Orchestration

Decides what a run reads and writes, which clock picks rows, how long a run may take and how a backfill is cut. Unit of commit: `de-design-principles`. Lookback: `pipeline-design-patterns`. Backfill beside live readers: `pipeline-operations`.

## Refuse
- One task per dbt model or SQL file when the engine already orders the graph: thousands of task instances per run load the scheduler for no better retry. Lifts for a model with its own retry, owner or sensor.
- A streaming job as a task that never ends: its timeout is fiction and a retry starts a second consumer. Lifts never: `streaming`.
- Fan-out sized by input (one mapped task per file or row): `max_map_length` 1,024 by default in Airflow 3. Lifts over a bounded set of partitions.

## Rules
1. Name the clock the interval selects on and the day readers already filter `dt` by. A run that opens day D's folder and filters on event time D loses every row stamped D that lands in D+1's folder; widening the filter moves the loss to later rows. Read by arrival, assign each row to the partition of the day readers filter by (`created_at`, else the `updated_at` day the old job used), merge into every partition the arrival touched. Arrival-day `dt` renames the partition for every reader; on `updated_at` a key updated across midnight sits in two partitions and readers sum both. Flip: event-time selection when the producer seals each event day with a marker; arrival-day `dt` or appended versions only when the readers agree. Check: `orders_tasks.py reconcile` exits 0 (per event day, exported keys and values equal what the readers' CSV reader returns).
2. Partition D changes until the run of arrival D+L has finished, L the largest lag `orders_tasks.py lag` reports over retained history. Give readers L; D is final once the `_runs` marker of D+L exists. Check: that marker is absent while D is still being rewritten.
3. A task reruns alone: the interval arrives as parameters, it writes only partitions it read rows for, a completion marker comes last. No clock and no logical date in task code: at one 00:00 trigger `ds` is the 27th under a data-interval timetable and the 28th under a cron string. Check: DAG007 empty; a rerun and a reverse-order run give identical bytes.
4. Two writers of one target never overlap: two runs that read, merge and write one partition interleave and the second drops the first's rows. Serialise per target with a one-slot pool, `max_active_runs=1` or `target_lock`. A worker killed inside the lock leaves `_lock` and fails every later run of that partition, so the kill hook removes it. Check: a second holder is refused.
5. Every task returns rows read, written and rejected for its interval, and `read = written + rejected` holds before the completion marker: a task that drops rows uncounted succeeds green. Flip: a byte copy reports files and bytes. Check: `orders_tasks.py run` prints the three; a clean rerun writes 0.
6. Pass a data-interval timetable. In Airflow 3 a cron string or `timedelta` schedule is a trigger timetable with `data_interval_start == data_interval_end`: every interval filter selects nothing and the run succeeds with zero rows. Check: DAG004.
7. Write the run budget: sensor timeout + sum over tasks of ((retries + 1) x execution timeout + backoffs) <= run timeout <= deadline - start - publish. Airflow 3 waits up to 2 times `retry_delay x 2^(try-1)` before the cap, so budget the factor 2; the sensor default timeout is 7 days. The sum is serial: list only the critical path of parallel branches. Check: `run_guards.py budget` exits 0.
8. Catch-up off leaves silent gaps: a scheduler down from the 21st resumes at the latest interval; the week between never runs. An interval load whose source keeps history takes `catchup=True` with `max_active_runs=1`. Flip: a current-state snapshot takes `catchup=False`. Check: `run_guards.py gaps`, run outside the scheduler, exits 0.
9. Remote work outlives the task: killing the process that submitted a query or Spark job leaves it running and the retry submits a second writer. Key each job `dag/task/interval`, attach to a running job with that key before submitting, cancel by key in the kill hook. Check: kill a task mid-run; the job list shows one job.
10. A run fired because two inputs updated says nothing about which partitions: orders for the 27th and a payments fix for the 24th join mismatched days. Rebuild only partitions present on both sides, taken from the event payloads; the rest wait. Check: `aligned_partitions`.
11. Backfill: dry run first and read the count. Airflow 3 `--reprocess-behavior failed` skips succeeded intervals and `none` skips every existing run, so a restatement after a logic fix needs `completed`.
12. A day is a business-zone day: the timetable runs in that zone, daylight-saving days are 23 or 25 hours, the partition key is the local date. Check: `Interval.business_day` across both changes.

## Forks to measure
- Waiting on upstream: deferrable sensor, a schedule at p99 arrival that fails fast, or a producer event. Metric: marker-to-partition latency and slots held. Tie: the producer event.
- Backfill chunk: one run per interval against range runs. Metric: wall time and redo cost of a failed chunk. Tie: per interval.
Protocol: `pipeline-change`.

## Checklist
- [ ] Before the fix: `reconcile` and `lag` output quoted, missing and wrong keys named (`--clock updated_at` when rows lack `created_at`); after it `reconcile` exits 0
- [ ] A test with the lost row's shape failed on the old code; RED output kept
- [ ] Reply names the rejected fix and the row it still loses and each added failure with its guard
- [ ] Every arrival interval since the first affected one rerun; reverse order gives identical partitions
- [ ] `check_dag_file.py dags/*.py`, `run_guards.py budget` and, from outside the scheduler, `run_guards.py gaps` exit 0
- [ ] The backfill dry run lists the intended number of intervals
- [ ] `rg -n '^\s*(#|--)|"""' <files you wrote>` prints nothing

## References
[Worked example](references/worked-example.md). [Failure modes](references/failure-modes.md). DAG [assets/orders_daily_dag.py](assets/orders_daily_dag.py), budget [assets/orders_daily_budget.json](assets/orders_daily_budget.json).

```
python ${CLAUDE_SKILL_DIR}/scripts/orders_tasks.py run 2026-11-28 --exports EXPORTS --warehouse WAREHOUSE
python ${CLAUDE_SKILL_DIR}/scripts/orders_tasks.py reconcile --exports EXPORTS --warehouse WAREHOUSE
python ${CLAUDE_SKILL_DIR}/scripts/run_guards.py budget ${CLAUDE_SKILL_DIR}/assets/orders_daily_budget.json
python ${CLAUDE_SKILL_DIR}/scripts/run_guards.py gaps 2026-11-01 2026-11-28 --warehouse WAREHOUSE
python ${CLAUDE_SKILL_DIR}/scripts/check_dag_file.py dags/*.py
```
