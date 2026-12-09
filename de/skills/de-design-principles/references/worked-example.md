# Worked example: should the nightly orders fact go incremental?

A 3.2M-row orders fact is rebuilt every night. The ask is to make it incremental. Rule numbers refer to [SKILL.md](../SKILL.md).

## Source facts

- 90 days of history, about 33,000 new orders a day.
- Each day 2% of orders from the previous 5 days change; one in ten of those changes is stamped up to 21 minutes before midnight and commits after the previous run read the source (a long transaction, rule 2).
- One in 25 changed orders becomes `failed` and must leave the fact.
- 0.3% of orders from the previous 5 days are hard-deleted. The source has no log the pipeline may read, so a delete arrives only by key diff (rule 5).
- The longest stamp-to-commit gap in this source is 21 minutes; the lookback is 60 minutes.

## Arms

| Arm | What it does each day |
|---|---|
| rebuild | `CREATE OR REPLACE TABLE fct AS SELECT ... WHERE status <> 'failed'` |
| after_max | upsert source rows with `updated_at > max(fct.updated_at)` |
| guarded | upsert rows with `updated_at` in `[day - 60 min, day + 1)`, drop changed rows now `failed`, delete fact ids absent from the source |

## Run

```
python ${CLAUDE_SKILL_DIR}/scripts/rebuild_vs_incremental.py --rows 3000000 --days 7
```

Seven days applied, DuckDB 1.5.3, 2 threads, a database file in a temp directory. The source's changes are flushed before the timers start and every arm is timed through `CHECKPOINT`, so each arm pays to write its table to storage:

| arm | median s | max s | rows | extra | missing | deleted ids present | older version |
|---|---|---|---|---|---|---|---|
| rebuild | 0.539 | 0.587 | 3229036 | 0 | 0 | 0 | 0 |
| after_max | 0.062 | 0.152 | 3232526 | 5676 | 2186 | 3400 | 2276 |
| guarded | 0.233 | 0.337 | 3229036 | 0 | 0 | 0 | 0 |

`extra` and `missing` are `except all` against the rebuild in each direction. Three runs gave rebuild medians of 0.525 to 0.542 s and guarded medians of 0.223 to 0.233 s.

The previous version of the script timed the same arms in an in-memory database, with no commit. Three runs gave rebuild medians of 0.187 to 0.192 s and guarded medians of 0.213 to 0.243 s: the increment looked slower than the rebuild because the write to storage, which is what an increment saves, was never paid.

## Decision

| Question | Answer | Evidence |
|---|---|---|
| Does the rebuild break a budget? | No: 0.54 s against a nightly slack of hours | median of 7 rebuilds, file-backed |
| Is the fast increment correct? | No: 3,400 deleted ids kept, 2,276 rows on an older version | after_max row |
| Is a correct increment faster? | Yes: 0.23 s against 0.54 s, 2.3 times faster; in memory it was slower | guarded row, both runs |
| Choice | Keep the rebuild: no budget is broken. When the slack breaks, ship the guarded arm with its equals-rebuild test and a scheduled diff against a rebuild | rule 4 |

## Replay drill

```
python ${CLAUDE_SKILL_DIR}/scripts/replay_drill.py
python ${CLAUDE_SKILL_DIR}/scripts/mutate.py
```

`replay_drill.py` runs the same load shape on SQLite: keyset extract on `(updated_at, order_id)`, a batch claimed by id, a key set and source control totals landed in the extract transaction, an upsert guarded by a trigger-kept `row_version` drawn from one global sequence (so a delete and re-insert still rises), a tombstoning key diff from newer snapshots only, and the checkpoint `max(hwm, interval_end)` written after the sink commit. Result: 17 passed, 0 failed. `mutate.py` removes one guard at a time; each of its 21 mutants fails its named case:

| Mutant | Case that fails |
|---|---|
| guard on `updated_at` instead of `row_version` | interleaved writers: silver kept `('cancelled', 1000)`, source `('cancelled', 900)` |
| guard `>=` | re-extract under a new batch id rewrote unchanged rows |
| per-row version counter | a deleted and re-inserted key restarted at 1; the guard rejected it and the correction run could not land it |
| checkpoint written before the sink | a crashed run's window was never read by the next interval |
| no guard; checkpoint without `max` | replay of the 20th overwrote a newer row; moved the checkpoint back |
| no lookback; no `min(checkpoint, start)` | a commit stamped 20 minutes before the interval end missed; a skipped day never read |
| unbounded read with a data-max checkpoint | a 2099 stamp hid the skipped 23rd |
| keyset on the timestamp alone | three rows with one timestamp, page size 2: one lost |
| no key diff; key diff on replay; physical delete | deleted order stays live; replay deletes order 3; replay resurrects order 2 |
| controls taken from the target | the lost update showed delta (0, 0) |
| retry appends; replay past key lifetime runs | a partition doubled; a CRM message sent twice |

Crash points of this design:

| Crash point | State after crash | Retry | Outcome |
|---|---|---|---|
| During extract | landing transaction rolled back | re-extracts the window | same batch |
| After landing, before upsert | batch present, silver untouched | claim exists, upserts the landed batch | converges |
| After upsert, before checkpoint | silver updated, checkpoint old | re-reads a window holding the batch; the guard makes it a no-op | converges |
| Checkpoint before upsert | checkpoint ahead of data | next window starts late | silent loss up to the lookback |

## Postgres 17, two sessions

`tests/de/test_de_design_principles.py` with `DE_PG_DSN` set. The repricing session ran `SELECT now()`, the cancel session updated and committed, the load read, the repricing session updated `amount` and committed. Final source row `('cancelled', 900, row_version 3)` with an `updated_at` 60 ms older than the cancel's. A guard on `updated_at` kept `('cancelled', 1000)`; a guard on `row_version` kept `('cancelled', 900)`. In the landing race, two sessions both counted 0 rows for batch `b1` and landed 6 rows; with a primary-key claim the second session blocked, then claimed nothing, and the batch held 3.

## Rewrite amplification

```
python ${CLAUDE_SKILL_DIR}/scripts/rewrite_amplification.py --rows 200000 --rows-per-file 100,700,5000
```

| rows per file | files | changed share | files rewritten | measured untouched | (1 - share)^rows_per_file |
|---|---|---|---|---|---|
| 100 | 2000 | 0.001 | 194 | 0.9030 | 0.9048 |
| 100 | 2000 | 0.01 | 1267 | 0.3665 | 0.3660 |
| 700 | 286 | 0.001 | 142 | 0.5035 | 0.4964 |
| 700 | 286 | 0.01 | 286 | 0.0000 | 0.0009 |
| 5000 | 40 | 0.001 | 40 | 0.0000 | 0.0067 |
| 5000 | 40 | 0.01 | 40 | 0.0000 | 0.0000 |

Parquet files written with pyarrow 14.0.2; a file counts as rewritten when its key column holds a changed key.

## Ran / did not run

- Ran: the three scripts above on Python 3.11.3 with DuckDB 1.5.3, SQLite 3.40.1 and pyarrow 14.0.2; the rebuild-versus-increment timing both file-backed and in memory; the Postgres 17.12 interleaving, landing race and autumn-hour cases.
- Did not run: any table format commit (merge, overwrite, merge-on-read), so rule 10's write-path fork has no measured arms here; any warehouse engine.
