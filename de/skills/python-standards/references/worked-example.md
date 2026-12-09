# Worked example: the orders loader

`assets/orders_loader/` is a vendor-orders loader built to the rules, on Python 3.11. `boundary.py` turns one page
into `Order` values and typed rejects. `sinks.py` holds the `OrderSink` port, the in-memory fake and one SQL adapter
with a `Dialect` value per engine (SQLite, Postgres, MySQL): only SQL text and type conversion differ, so one adapter
plus a dialect, not two classes. `run.py` reads pages, enforces the run threshold, moves the checkpoint and returns the
exit code; `__main__.py` is the entry point that hands that code to the process. `pyproject.toml` carries the ruff and
mypy block and `uv.lock` the pins. Tests: `tests/test_boundary.py`,
`tests/test_sink_contract.py` (one suite over the fake and every engine), `tests/test_run.py`,
`tests/test_process_exit.py` (one subprocess per exit code).

## Ran

System interpreter (Python 3.11.3, pydantic 2.14.2, pandas 2.0.0, SQLite 3.40.1, ruff 0.4.4, mypy 1.10.0), in
`assets/orders_loader/`, no database variables set:

```
python -m pytest -q
40 passed, 14 skipped in 2.52s
python -m ruff check .
All checks passed!
python -m ruff format --check .
10 files already formatted
python -m mypy src tests
Success: no issues found in 10 source files
```

Locked environment, `uv.lock` in `assets/orders_loader/` (Python 3.11.16, pydantic 2.14.4, pytest 9.2.0, ruff 0.17.6,
mypy 2.4.1), one environment for all four commands:

```
uv sync --locked
uv export --locked --no-dev --no-hashes
uv run --locked ruff check .
All checks passed!
uv run --locked ruff format --check .
10 files already formatted
uv run --locked mypy src tests
Success: no issues found in 10 source files
uv run --locked pytest -q
40 passed, 14 skipped in 2.52s
```

`uv export` printed pydantic 2.14.4, pydantic-core, annotated-types, typing-extensions and typing-inspection. With
ruff 0.17.6 `orders_loader` counts as first party and the imports of the tests were reported out of order until
`src = ["src"]` was set; with ruff 0.4.4 the setting changes nothing, so both versions pass the one tooling block.

Shared virtual environment (Python 3.11.16, psycopg 3.3.9, PyMySQL 1.2.4) against Postgres 17.12 and MySQL 8.4.13,
with `DE_PG_DSN` and `DE_MYSQL_DSN` set:

```
python -m pytest -q
54 passed in 66.75s (0:01:06)
```

## Decisions

| Decision | Chosen | Rejected | Measured reason |
|---|---|---|---|
| Id type | `str` | `int` | lax `int` read `"00042"` as 42; pandas read 9007199254740993 as 9007199254740992.0 |
| Money parse | `json.loads(raw, parse_float=Decimal)`, then `model_validate` | `model_validate_json` | `model_validate_json` read 4567890123456789.12 as 4567890123456789 |
| Money store | text on SQLite, `numeric(18,2)` on Postgres, `decimal(18,2)` on MySQL | a SQLite `real`, `numeric` or `decimal(18,2)` column | those columns returned ...789.0 and ...789 for the text 4567890123456789.12; sqlite3 refused to bind a `Decimal` |
| Status | `str` mapped to `OrderStatus` with `UNKNOWN` and a counter, the vendor value kept beside it | closed `StrEnum` field | `partially_refunded` raised `literal_error` on a closed set |
| Write guard | `(updated_at, seq)` newer-than in the statement | `updated_at` alone | time-only guard: the tie fed in reverse order kept the older payload on SQLite and Postgres |
| MySQL assignment order | payload columns, then `seq`, then `updated_at` | guard column first | guard first: `updated_at` moved to 20 while the payload stayed 1 |
| Checkpoint | `resume_cursor` cleared at the end, `watermark` kept, `run_max` carried across a resume, `last_rows_in` stored at the end | one cursor | the mutant that stores an empty checkpoint at the end failed `test_finished_run_stores_a_watermark_and_no_resume_cursor` |
| Threshold | `rejected >= 5 and rejected > 0.02 * total`; total is the larger of rows so far and the last run's rows mid-run, the run's own rows at the end | rows so far | rows so far: 5 bad rows on the first page of a 110-row run were judged 5 of 10 and exited 65; per page: 5 bad rows on one page of a 110-row run failed it |
| Exit codes | 0, 3 partial, 65 contract, 75 retry, read from the process | 1 for every failure | with 75 changed to 65, `Exit.RETRY` became an alias of `Exit.FATAL` and only the distinct-codes test failed; the process tests read 0, 3, 65 and 75 from `python -m orders_loader` |
| Write path | `executemany` | multi-row values, copy then merge | fork below: at page size every arm overlaps |

## Mutation run

`tests/de/test_python_standards.py` hands each guard's mutant to `pipeline-testing`'s `mutate.py`, which copies the
package, runs the suite on the copy, and counts a kill only on pytest exit 1 after a green baseline. 25 mutants on the
fake and SQLite and 4 on Postgres and MySQL, each killed by the test the mutant names:

| Mutant | Killed by |
|---|---|
| `fake_sink_without_guard` | `test_replayed_older_page_never_overwrites_newer[fake]` |
| `sqlite_guard_without_tiebreak`, `postgres_guard_without_tiebreak` | `test_equal_timestamps_resolve_by_sequence_in_either_arrival_order` |
| `mysql_guard_column_assigned_first` | `test_newer_version_replaces_older[mysql]` |
| `upsert_without_commit` | `test_upsert_is_committed_for_other_sessions` on all three engines |
| `money_through_float` | `test_money_from_a_json_number_keeps_every_digit` |
| `envelope_errors_show_input` | `test_contract_failure_log_holds_no_payload` |
| `checkpoint_before_sink_commit`, `resume_cursor_dropped` | `test_checkpoint_does_not_move_when_the_sink_write_fails` |
| `threshold_per_page` | `test_rejects_bunched_on_one_page_are_judged_against_the_whole_run` |
| `threshold_on_the_run_prefix`, `checkpoint_without_run_total` | `test_rejects_bunched_on_the_first_page_are_judged_against_the_last_run` |
| `threshold_ignores_the_run_own_total` | `test_a_run_smaller_than_the_last_is_judged_on_its_own_total_at_the_end` |
| `threshold_without_minimum_count` | `test_a_single_reject_in_a_small_run_is_counted_not_fatal` |
| `retry_shares_the_fatal_code` | `test_exit_codes_are_distinct_for_the_scheduler` |

Two mutants survived the first draft of the suite, and each survivor was a missing fixture:

- `envelope_errors_show_input` survived while the log test grepped the whole email. The error text truncates the
  record: `input_value={'items': [{'order_id': '...d.person@example.com'}]}`. The full address never appears, its tail
  does. The test now greps `@example.com`; `test_a_leak_test_that_greps_the_whole_email_lets_the_unhidden_input_mutant_live`
  puts the full-address grep back and shows the mutant surviving in `tests/test_run.py`. The boundary suite gained
  `test_broken_envelope_raises_a_contract_error_whose_text_holds_no_payload`, which kills the same mutant on the error text.
- `upsert_without_commit` survived the 31 SQLite and fake tests that read back through the writer's connection,
  which sees its own uncommitted rows. `test_upsert_is_committed_for_other_sessions` counts from a second session.

The first prefix-threshold fix was found by review, not by the suite: the bunched-rejects test passed because its
bunched page came last. The first-page case was written first and failed on the unchanged code
(`ContractError: 5 of 10 rows rejected`); the two new threshold mutants and the checkpoint field each have a test that
kills them.

`mutate.py --ops boundary` turns the guard's `>` into `>=`; on SQLite it survived all local tests. It differs only
when one `(updated_at, seq)` carries two payloads, which the vendor contract excludes, so it stays as an equivalent
mutant and is listed here rather than chased with a fixture.

## Fork: bulk write path

`python scripts/bulk_paths.py --rows N --runs R --database a6`: each arm runs once as a discarded warm-up, then R timed
runs. A run deletes the table, seeds an older version of every second key, then times one path loading N rows (1
percent repeated keys) through to commit. Every arm ended with the same fingerprint (count, sum of amounts, sum of
`seq`, min and max key), so all passed the correctness gate. Ranges are seconds over the timed runs.

| Engine | Path | 500 rows, 5 runs | median | 5,000 rows, 3 runs | median |
|---|---|---|---|---|---|
| Postgres | executemany | 0.079 to 0.371 | 0.112 | 0.412 to 0.483 | 0.437 |
| Postgres | multi-row values | 0.063 to 1.228 | 0.109 | 0.203 to 0.268 | 0.225 |
| Postgres | copy then merge | 0.058 to 0.143 | 0.069 | 0.124 to 0.169 | 0.164 |
| MySQL | executemany | 0.145 to 1.423 | 0.197 | 0.282 to 0.731 | 0.617 |
| MySQL | multi-row values | 0.147 to 0.258 | 0.183 | 0.540 to 2.787 | 1.306 |
| MySQL | staging then merge | 0.170 to 0.200 | 0.192 | 0.748 to 1.332 | 1.238 |

The loader commits one page (500 rows at most) at a time. At that size every arm's range overlaps the others on both
engines: a tie, and the tie keeps `executemany`, which needs no batch dedupe and no staging table. At 5,000 rows on
Postgres copy then merge (0.124 to 0.169 s) and multi-row values (0.203 to 0.268 s) sit wholly below `executemany`
(0.412 to 0.483 s), so a backfill writing 5,000-row batches on Postgres takes copy then merge; on MySQL the ranges still
overlap. The run is noisy (one MySQL `executemany` run took 1.423 s against 0.145 s for the fastest), so the verdict
holds for this machine only. PyMySQL's `executemany` already sends a single statement: `Com_insert` rose by 1 for a
1,000-row `as new` upsert.

## Fork: dataframe engine

`python scripts/rss.py --rows 1000000` generates a CSV, reads it with pandas 2.0.0 in a fresh process for the first 1
percent of rows and for all of them, and prints the peak working set: 76.4 MB for the sample, 238.7 MB for the full
read, 7,635 MB for the sample times 100. Interpreter and library memory is fixed, so the multiplication turns it into
a 32 times overstatement; the fork measures one full run on the largest partition.

## Did not run

- The fork-safety rule: Windows has no `fork`; recorded as asserted.
- The dataframe-engine fork inside the loader: it has no dataframe step; `scripts/rss.py` measures a generated file.
