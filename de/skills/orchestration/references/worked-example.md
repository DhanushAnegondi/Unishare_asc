# Worked example: the orders DAG that lost late rows

Rule numbers refer to [SKILL.md](../SKILL.md). Files: [orders_tasks.py](../scripts/orders_tasks.py),
[run_guards.py](../scripts/run_guards.py), [check_dag_file.py](../scripts/check_dag_file.py),
[airflow_semantics.py](../scripts/airflow_semantics.py), [orders_daily_dag.py](../assets/orders_daily_dag.py),
[orders_daily_budget.json](../assets/orders_daily_budget.json). Commands run from an empty directory, except the
`python -c` and `pytest` lines, which run from the repo root.

## Situation

Upstream writes one folder per arrival day, `exports/<day>/orders.jsonl`, then `_SUCCESS`. The old task for day D
opened D's folder, kept rows with `updated_at` in [D, D+1) and wrote `orders/dt=D/part-0.csv`. Every run was green.

`orders_tasks.py fixture` writes three arrival days of 100 orders, plus three rows stamped 23:58 to 23:59 that landed
in the next day's folder and one row stamped 00:00:20 that landed in the previous day's folder, under customer
`acme, inc`. Each row carries `created_at` and `updated_at`.

## Run

The old selection over the fixture is asserted by a test: exported 304, loaded 300, missing `o0301` to `o0304`.

```
$ python -m pytest tests/de/test_orchestration.py -k fixture -q
.                                                                        [100%]
1 passed, 38 deselected in 0.20s
```

Lag between creation day and arrival folder, then the new task per arrival day, then a rerun of the 27th:

```
$ python ${CLAUDE_SKILL_DIR}/scripts/orders_tasks.py fixture --exports exports
{"2026-11-26": 100, "2026-11-27": 102, "2026-11-28": 102}
$ python ${CLAUDE_SKILL_DIR}/scripts/orders_tasks.py lag --exports exports
{"-1": 1, "0": 300, "1": 3}
$ python ${CLAUDE_SKILL_DIR}/scripts/orders_tasks.py run 2026-11-26 --exports exports --warehouse warehouse
{"interval": "dt=2026-11-26", "partitions": {"dt=2026-11-26": 100}, "rows_read": 100, "rows_rejected": 0, "rows_written": 100}
$ python ${CLAUDE_SKILL_DIR}/scripts/orders_tasks.py run 2026-11-27 --exports exports --warehouse warehouse
{"interval": "dt=2026-11-27", "partitions": {"dt=2026-11-26": 1, "dt=2026-11-27": 100, "dt=2026-11-28": 1}, "rows_read": 102, "rows_rejected": 0, "rows_written": 102}
$ python ${CLAUDE_SKILL_DIR}/scripts/orders_tasks.py reconcile --exports exports --warehouse warehouse
dt=2026-11-26 exported 101 loaded 101 missing 0 wrong 0 extra 0
dt=2026-11-27 exported 102 loaded 100 missing 2 wrong 0 extra 0 first ['o0302', 'o0303']
dt=2026-11-28 exported 101 loaded 1 missing 100 wrong 0 extra 0 first ['o0201', 'o0202', 'o0203', 'o0204', 'o0205', 'o0206']
exit 1
$ python ${CLAUDE_SKILL_DIR}/scripts/orders_tasks.py run 2026-11-28 --exports exports --warehouse warehouse
{"interval": "dt=2026-11-28", "partitions": {"dt=2026-11-27": 2, "dt=2026-11-28": 100}, "rows_read": 102, "rows_rejected": 0, "rows_written": 102}
$ python ${CLAUDE_SKILL_DIR}/scripts/orders_tasks.py reconcile --exports exports --warehouse warehouse
dt=2026-11-26 exported 101 loaded 101 missing 0 wrong 0 extra 0
dt=2026-11-27 exported 102 loaded 102 missing 0 wrong 0 extra 0
dt=2026-11-28 exported 101 loaded 101 missing 0 wrong 0 extra 0
exit 0
$ python -c "import pathlib; print({p.parent.name: len(p.read_text().splitlines()) - 1 for p in sorted(pathlib.Path('warehouse/orders').glob('dt=*/part-0.csv'))})"
{'dt=2026-11-26': 101, 'dt=2026-11-27': 102, 'dt=2026-11-28': 101}
$ python ${CLAUDE_SKILL_DIR}/scripts/orders_tasks.py run 2026-11-27 --exports exports --warehouse warehouse
{"interval": "dt=2026-11-27", "partitions": {"dt=2026-11-26": 1, "dt=2026-11-27": 100, "dt=2026-11-28": 1}, "rows_read": 102, "rows_rejected": 102, "rows_written": 0}
```

Partitions after the three runs total 304 of 304 exported, each key once. The rerun of the 27th writes 0 rows: every
arrival ties with the stored version. `test_rerun_and_reverse_order_give_identical_partitions` runs the days in
reverse and compares bytes; `test_an_order_updated_across_midnight_is_in_one_partition` shows a key whose
`created_at` is the 27th and whose update lands on the 28th staying in `dt=2026-11-27`.

Gap check with a day the scheduler never ran, then the run budget of the old DAG and of the shipped one. `OLD_BUDGET`
and `BAD_DAG` are constants in `tests/de/test_orchestration.py`; the first line writes them to files:

```
$ python -c "import json, sys; sys.path.insert(0, 'tests/de'); import test_orchestration as t; json.dump(t.OLD_BUDGET, open('old_budget.json', 'w')); open('nightly_orders.py', 'w').write(t.BAD_DAG)"
$ python ${CLAUDE_SKILL_DIR}/scripts/run_guards.py gaps 2026-11-25 2026-11-28 --warehouse warehouse
dt=2026-11-25
exit 1
$ python ${CLAUDE_SKILL_DIR}/scripts/run_guards.py budget old_budget.json
{"task_worst_min": [148, 148], "worst_case_min": 656, "window_min": 405, "problems": ["worst case 656 min exceeds run timeout 180 min", "sensor timeout 360 min alone exceeds run timeout 180 min"]}
exit 1
$ python ${CLAUDE_SKILL_DIR}/scripts/run_guards.py budget ${CLAUDE_SKILL_DIR}/assets/orders_daily_budget.json
{"task_worst_min": [102], "worst_case_min": 342, "window_min": 405, "problems": []}
exit 0
```

The old DAG: sensor 360 min, two tasks with 3 retries of 30 min, `retry_delay` 2 min doubling to a 20 min cap with
the factor 2 measured below, run timeout 180 min, deadline 07:00, publish 15 min. The shipped DAG: sensor 240 min,
one task with 2 retries, run timeout 360 min.

Static check of a nightly DAG written the way the old one started, and of the shipped DAG:

```
$ python ${CLAUDE_SKILL_DIR}/scripts/check_dag_file.py nightly_orders.py
nightly_orders.py:2: DAG002 module-level import of pandas; import it inside the task
nightly_orders.py:8: DAG001 requests.get() runs at parse time; move it into a task or a template
nightly_orders.py:9: DAG001 Variable.get() runs at parse time; move it into a task or a template
nightly_orders.py:13: DAG001 datetime.now() runs at parse time; move it into a task or a template
nightly_orders.py:13: DAG003 dag(...) without explicit catchup=
nightly_orders.py:13: DAG004 schedule='0 2 * * *' is a trigger timetable in Airflow 3: data_interval_start == data_interval_end; pass a data-interval timetable
nightly_orders.py:13: DAG005 default_args retries=0
nightly_orders.py:15: DAG001 Variable.get() runs at parse time; move it into a task or a template
nightly_orders.py:16: DAG006 FileSensor pokes in a worker slot; set deferrable=True or mode='reschedule'
nightly_orders.py:16: DAG006 FileSensor without timeout= waits up to the 7-day default
nightly_orders.py:16: DAG007 ds in a template: take the interval from data_interval_start/end
nightly_orders.py:24: DAG007 logical_date in task code: take the interval from data_interval_start/end
nightly_orders.py:25: DAG007 datetime.now() in task code: take the interval from data_interval_start/end
nightly_orders.py:28: DAG006 wait_for_marker pokes in a worker slot; set mode='reschedule'
nightly_orders.py:28: DAG006 wait_for_marker without timeout= waits up to the 7-day default
nightly_orders.py:33: DAG004 schedule=timedelta(days=1) is a trigger timetable in Airflow 3: data_interval_start == data_interval_end; pass a data-interval timetable
nightly_orders.py:33: DAG005 default_args execution_timeout=None
nightly_orders.py:33: DAG005 default_args retries=0
exit 1
$ python ${CLAUDE_SKILL_DIR}/scripts/check_dag_file.py ${CLAUDE_SKILL_DIR}/assets/orders_daily_dag.py
exit 0
```

No static check sees which clock a task selects on; only the reconciliation count does.

Airflow 3.0.6, `scripts/airflow_semantics.py` (DAG parse, timetables, config defaults, retry delay over 200 task
instances, backfill dry run on a SQLite metadata database with 5 runs, one failed):

```
{"airflow": "3.0.6", "catchup_by_default": false, "cron_string": {"manual_width_s": 0.0, "timetable": "CronTriggerTimetable"}, "data_interval_manual": ["2026-11-27T00:00:00+00:00", "2026-11-28T00:00:00+00:00"], "dry_run_runs_of_5_with_1_failed": {"completed": 5, "failed": 1, "none": 0}, "import_errors": {}, "max_map_length": 1024, "min_file_process_interval_s": 30, "next_after_11_20_catchup_False": "2026-11-29", "next_after_11_20_catchup_True": "2026-11-21", "retry_delay_max_ratio": [1.992, 1.992, 1.998], "sensor_default_timeout_s": 604800.0, "sydney_2026_04_05_hours": 25.0, "tasks": {"load": {"deferrable": null, "pool": "orders_partitions", "retries": 2}, "wait_for_export": {"deferrable": true, "pool": "default_pool", "retries": 2}}, "timedelta": {"manual_width_s": 0.0, "timetable": "DeltaTriggerTimetable"}, "timetable": "CronDataIntervalTimetable"}
```

`next_after_11_20_catchup_False` is the latest complete interval on the day the report ran. `retry_delay_max_ratio` is
the largest delay over `retry_delay x 2^(try-1)` per run: 1.992 to 1.998, so the budget uses 2; the smallest ratio
was not recorded.

## Decisions

| Decision | Arms | Measured | Choice | Rule |
|---|---|---|---|---|
| Selecting clock | event time inside the arrival folder; arrival folder with merge into the partition of the creation day | 300 of 304; 304 of 304 | arrival plus merge | 1 |
| Partition key | `updated_at`; `created_at` | a key updated across midnight in 2 partitions; in 1 | `created_at` | 1 |
| Partition write | content-named files plus `_current`; one `part-0.csv` plus `_versions/` | 2 data files in the directory after a rewrite; 1, prior bytes under `_versions/` | `part-0.csv` plus `_versions/` | 1 |
| Writers per partition | none; lock file | interleaved merge dropped o2; second holder refused | lock plus `max_active_runs=1` | 4 |
| Task result | rows read; read, written and rejected | a rerun writes 0 and rejects 102; counts add up or the run fails | all three | 5 |
| Schedule | cron string; `CronDataIntervalTimetable` | width 0 s; [27th, 28th) | data interval | 6 |
| Run budget | old; shipped | 656 against 180; 342 against 360 within 405 | shipped | 7 |
| Catch-up | off; on with `max_active_runs=1` | after an outage from the 21st, off resumes at the 29th | on, plus `gaps` | 8 |
| Restatement flag | `failed`; `completed` | 1 run; 5 runs | `completed` | 11 |

## Tests and mutants

`python -m pytest tests/de/test_orchestration.py -q`: the Airflow test is skipped unless `DE_AIRFLOW_PYTHON` names an
interpreter with Airflow. 19 edits to `orders_tasks.py` and `run_guards.py` (partition by `updated_at`, no lock, a marker
written first, a dropped last day in the gap check and others) were applied one at a time and each failed a test; the
harness is not shipped. The gap check dropping the last day survived the first pass and got a fixture with the last
day missing.

## Ran and did not run

- Ran: the commands above on Python 3.11; the Airflow 3.0.6 report on Windows with two import stubs (`fcntl` and
  `os.register_at_fork`), a SQLite metadata database, no scheduler, triggerer or worker process.
- Did not run: a scheduled run end to end, a deferred sensor in a triggerer, `on_kill` against a real warehouse or
  Spark job, a run past `max_map_length`, Dagster.
