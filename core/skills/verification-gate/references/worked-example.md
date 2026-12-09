# Worked example: gate record for the orders incremental load

The change is the incremental orders load and its suite from the `pipeline-testing` [worked example](../../pipeline-testing/references/worked-example.md). Every command, count and exit code below was observed on 2026-11-28; nothing is planned-as-done. Step numbers refer to "Before claiming an outcome" in [SKILL.md](../SKILL.md).

## Situation

A worker reports "load is idempotent, handles late data, all tests pass, ready for prod". The gate turns that sentence into separate claims, checks each against evidence, and narrows the report to what the evidence proves.

## What happened before the record was filled

Three pieces of evidence were rejected on the way. They are the reason the record has the columns it has.

| Evidence offered | Why rejected | Step | What replaced it |
|---|---|---|---|
| `pytest ... \| tee green.out; echo exit=$?` printed `exit=0` | `$?` is the exit status of `tee`, not pytest. The same run's output said `1 failed, 10 passed` | 4 | Rerun with `set -o pipefail` (or read `${PIPESTATUS[0]}`); exit status read from pytest itself |
| Mutation run reporting 5 of 5 mutants killed | The baseline suite was red at the time, so every mutant "failed" for the same unrelated reason; each mutant showed the same `1 failed` | 4, 5 | `mutate.py` now runs the unmutated suite first and aborts unless it exits 0; rerun after the baseline went green |
| Mutation results from before two schema-drift tests were added | The test file changed after that run, so the result describes a different suite | 3 | Fresh mutation run on the final test file digest |

A first mutation run also surfaced a survivor: removing the newer-than guard left the suite green. That is a finding, not a gate failure; the test was rewritten as a backfill case and the mutant is now killed.

## Filled claim ledger

### Verification claims: orders incremental load
Project / revision / environment: scratch copy of the example; `src/orders_load.py` sha256 `f7ce531db57e...`, `tests/test_orders_load.py` `2a64e093f883...`, `tests/mutate.py` `e7f028722a6b...`; Python 3.13.18, pytest 9.1.1, SQLite 3.45.1, Linux.
Tier and reason: Standard. One load, no prod deploy in scope; the record exists because the worker's claim mixed proven and unproven scope.
Evidence provenance: outputs are quoted in the Output section of the pipeline-testing example; all runs 2026-11-28 against the digests above; no evidence reused from earlier runs, because the test file changed after them.

| Claim | Acceptance criterion | Exact command/procedure | Exit/counts | Evidence path | Proven scope/gap |
|---|---|---|---|---|---|
| Tests pass | Intended file collected, all pass | `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_orders_load.py`, then `--collect-only -q` | exit 0; 11 collected, 11 passed, 0 skipped | green output | SQLite only |
| Selection collects the suite | Not exit 5 | `--collect-only -q` on the same path; negative control `-k nonexistent` | 11 collected; control: `11 deselected`, exit 5 | collect output | The command CI runs still needs the same check |
| Rerun is idempotent | Same interval twice: same row set, same count | `test_rerun_of_same_interval_is_idempotent` | pass | green output | Row sets compared as sets; PK prevents duplicates on SQLite only |
| Backfill does not regress newer state | Nov 1 reload keeps Nov 2 version | `test_backfill_of_past_interval_keeps_newer_state_from_later_interval`; mutant without guard | pass; mutant: 1 failed | green and red output | SQLite row-value comparison |
| Late data inside lookback is applied | Late Nov 1 row loaded by Nov 2 run, one row | `test_late_event_within_lookback_...` | pass; lookback mutant: 1 failed | green and mutation output | 3-day lookback only |
| Late data beyond lookback | Not loaded until explicit backfill | `test_late_event_beyond_lookback_waits_for_backfill` | pass | green output | Documents a gap; does not close it |
| No partial publish | Crash between write and commit leaves target empty | `test_crash_after_write_before_commit_publishes_nothing`; commit-early mutant | pass; mutant: 1 failed | green and mutation output | In-process exception, not a killed process |
| Suite catches plausible defects | Every listed mutant killed by pytest exit 1 | `python3 tests/mutate.py` | exit 0; 5 of 5 killed; baseline green | mutation output | 5 hand-chosen mutants, not a mutation tool's full set |
| Snowflake `MERGE` port behaves the same | Same fixtures, same expected sets on Snowflake | not run | unavailable | none | Gap: no sandbox credentials. Not N/A |
| Ready for prod | Requirements mapped, prod-engine checks, independent review | not run | unavailable | none | Not claimed |

### Failure and negative controls
Guard removed: `test_backfill_...` failed with the old `placed` row left in the target and the expected `paid` row missing. `-k nonexistent` returned exit 5, so a selection that collects nothing cannot pass as green.

### Review and remaining gates
No independent reviewer has run. Remaining: Snowflake sandbox run of the `MERGE` port (dialect tests, rule 6 of `pipeline-testing`), ponytail review of the tests, a test with a duplicate source key on the prod engine.

## Report sent

> Orders load: 11 of 11 tests pass on SQLite 3.45.1 (exit 0, 11 collected); 5 of 5 mutants killed. Proven on SQLite: rerun idempotence, backfill keeps newer state, late rows within the 3-day lookback, no partial publish on an in-process crash. Not proven: Snowflake `MERGE` behavior (not run, no sandbox), behavior after a killed process, rows older than the lookback (needs a backfill by design). Not ready for prod: the Snowflake run and independent review are still open.

The worker's "ready for prod" is withdrawn rather than softened; "all tests pass" is kept with its engine and count.

Run in the session that wrote this file: the pytest, collect-only, `-k nonexistent` and mutation commands above, and the `tee` versus `pipefail` exit-status comparison, with Python 3.13.18 and bash.
