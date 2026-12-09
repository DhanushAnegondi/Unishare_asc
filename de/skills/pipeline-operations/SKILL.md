---
name: pipeline-operations
description: Contain, diagnose, backfill, restate and retire running pipelines. Use when a pipeline failed, is late, wrong or costly.
---
# Pipeline operations

Runs what is in production: containment, signals, backfills beside live readers, restatement, retirement. Building the backfill job: `orchestration`. Rule forms and publish gates: `data-quality`. Proving old equals new: `pipeline-change`. Erasure across copies: `data-governance`.

## Refuse
- Auto-remediation of a data defect (rerun, skip, mark success past a failed check): it overwrites the evidence and republishes wrong rows. Lifts for an infrastructure failure whose rerun is idempotent.
- A rerun that bypasses the run ledger: the next claim cannot see it, two writers overlap and the attempt count lies. Lifts never.
- Rewriting a range in place while a reverse-ETL or partner push reads it: the push ships a half-restated state. Lifts when the push is paused or the swap is one transaction.

## Rules
1. Contain before diagnosing and before the first write. Declare each dataset fail-closed or fail-open and build the pin: readers go through a view over `last_complete_date`, so containment is one update. With no pin, pause the least reversible reader and restate into a shadow table swapped in one transaction, or tell each reader the window first: a read mid-backfill mixes two code versions. Check: `ops_drill.py`: 0 rows visible after the pin; `restate_drill.py`: a reader sees 2 versions in place, 1 with the swap.
2. At declaration, list who already read the bad interval; severity follows the least reversible sink.
3. Completeness against the same weekday over the last N weeks, N large enough that the exclusions leave samples (4 leaves 2), without incident runs and calendar days, naming the day if it is one: 2,000 rows against 3,000; with the incident week or the shutdown day left in, the baseline drops to 2,403 or 2,493. Count files against the producer's manifest by name, rows and key checksum: a re-sent file with the right count and other keys is a gap.
4. Keep an evidence copy before the first rewrite and build the restatement diff from it: per interval, rows, the measure before, after and the delta. Readers, finance and the correction reconcile against it; without the copy the before side is gone. Flip: a table with time travel inside retention, whose snapshot id is the copy. Pin the window as dates, not `max(day)` or today (a rolling sweep excepted): the next nightly slides it and a rerun drops the first day from the diff and delta file (-28.76 of +662.55). Check: rerun after the nightly; tables and exports byte-equal.
5. A rerun claim is one conditional update read by its affected-row count, with owner, lease and preconditions (manifest clean, evidence kept, version deployed) inside the statement; a refusal is not an attempt. Fence the write on owner and attempt in the transaction that updates the ledger: a worker whose lease was taken writes nothing. A ledger kept elsewhere cannot fence: the write carries its attempt and readers take the highest verified one. Check: the lease and re-send scenarios.
6. Verify a chunk on rows and distinct keys against the planned count. A part 2 re-sent with part 1's keys wrote 3,000 rows, 2,000 keys; a row count passes it.
7. A live run with a lookback overwrites a backfill. A 45-day backfill on the fixed code beside a 3-day lookback on the old release put the last 3 days back on the old code (`v1` 3, `v2` 42). Deploy the fix first or lock the partitions. Check: one `code_version` per restated partition.
8. A restatement does not propagate by itself. A dependent incremental on the last day it rolled re-read 0 of 45 restated days; keyed on its source's load sequence it re-read 45, then 0. Change the dependent's own selection to the source's load sequence, then run it in lineage order: a recompute inside the backfill leaves the next restatement stale. Check: reload one old source interval; the dependent's scheduled job re-reads it.
9. Backfill newest first when intervals are independent, so readers regain recent days first; oldest first when state carries forward: a running total rebuilt newest first was wrong on 44 of 45 days, oldest first on 0.
10. A closed period is corrected in the open one: per-day deltas in a file beside the one sent (17 October days, +662.55 USD net), never a rewrite of what was sent.
11. Source retention caps the promise: a backfill reaches back only as far as raw input is kept, and a replay from raw brings erased subjects back unless raw was erased first. A recovery point is real only inside snapshot and log retention: check both before promising a rollback; pause expiry and vacuum at declaration.
12. Page on predicted breach: deadline minus now below p95 of remaining runtime plus response time (p95 95 min, response 30: page below 125 min left). A retry that succeeds does not page; a retried share of attempts above the task's own baseline (per task, against the prior window) opens a ticket.
13. Freshness is the end of the unbroken run of successful intervals, read by a check outside the orchestrator that fails closed: a failed interval holds it there whatever succeeds after, an old backfill moves nothing, an unreadable run table alarms. Check: 26th and 28th succeed, 27th fails: complete to the 27th.
14. Retire a dataset with a lookback of at least the longest reader cadence (13 months when finance reads it yearly), readers found through views and BI service accounts in access history, then a timed brown-out before the drop.

## Forks to measure
- Backfill chunk: day, week or month. Metric: wall time and redo cost of a failed chunk measured under live load. Tie: the smaller chunk.
Protocol: `pipeline-change`.

## Checklist
- [ ] Each dataset declares fail-closed or fail-open; the pin is one update, or readers were told the window
- [ ] Readers of the bad interval listed; severity from the least reversible sink
- [ ] Per-interval diff (rows, before, after, delta) from the evidence copy, quoted in the reply; dates pinned
- [ ] Claims are conditional updates; writes fenced on owner and attempt
- [ ] Fix deployed, or the live run paused, before the backfill starts
- [ ] One code version per restated partition
- [ ] Every dependent's own job re-reads a reloaded old interval and equals a recomputation from source
- [ ] Closed periods corrected by a delta file
- [ ] Freshness check outside the orchestrator fails closed and stops at a failed interval
- [ ] `rg -n '^\s*(#|--)|"""' <files you wrote>` prints nothing

## References
[Worked example](references/worked-example.md): a partner feed short on a holiday. [Failure modes](references/failure-modes.md). Runbook [assets/recovery-runbook.md](assets/recovery-runbook.md).
