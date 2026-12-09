---
name: pipeline-design-patterns
description: "Choose and build the extract and write path: cursor, CDC apply, file or API identity, merge or overwrite. Use when rows move from a source into a table."
---
# Pipeline design patterns

Builds how rows leave a source and land in a table. Invariants: `de-design-principles`; DLQ mechanics and event lateness: `streaming`; reject thresholds: `data-quality`.

## Refuse
- A circuit breaker in a batch job. Lifts when the job calls a service other callers share.
- A streaming path beside the batch path for one table. Lifts when the same change retires the batch path.
- Comment lines or docstrings in files you write where the repo's code has none. Lifts where it has them; a limit goes in the reply.
- Quarantine for a typed database source. Lifts for file or free-text rows that fail alone.
- A connector that hides the log position from the sink. Lifts when the position lands beside each row.
- Three landed copies for one consumer. Lifts when a second consumer needs another shape.

## Rules
1. Extract by what the source can prove, in this order: log position, immutable file set, per-row version, timestamp cursor with lookback ([patterns](references/patterns.md)). Never a transaction id: an older transaction that commits after a newer one was read carries the smaller id, and the cursor skips it. Check: the extract names its position column.
2. Timestamp cursor: lookback is the longest commit lag (writer transaction, replica lag, clock skew), bounded by a source timeout or measured as commit time minus stamp. Predicate `>=` on (cursor, key), then dedup on key. Re-read factor is (cadence + lookback) / cadence. Past the read budget, move to the log. Check: `lookback_cost.py` on the measured gap.
3. The cursor advances after the sink commit, in the same transaction where the sink allows; ahead of it, a crash loses up to the lookback. Check: kill between commit and advance, rerun, diff.
4. CDC apply orders by (key, source log position) only. Timestamps tie and kept `cancelled` over a later `refunded`; offsets do not compare across partitions or a repartition. Guard the upsert with incoming position above stored, or a redelivered older update revives a delete. Print events read = keys + superseded and keys = live + deleted; a remainder fails the run. Check: the build's own test, fed every hazard in rules 4 and 5, fails on a copy ordered by event time.
5. An update can omit unchanged large columns: Postgres decodes `unchanged-toast-datum`; under REPLICA IDENTITY FULL the old image holds the value, the new image still the marker. Never write it: keep the last real value; on a key's first event mark the column missing.
6. A merge that prunes target partitions is safe only when the partition column never changes for a key. A moved order date was inserted twice; prune from the minimum target value of the batch's keys. Check: count against distinct keys.
7. Write path by measurement at 1x and 10x: merge copy-on-write, merge-on-read, partition overwrite. Dynamic overwrite leaves a partition that lost all rows untouched, so a moved key's old row stays. Overwrite old and new partitions of changed keys. Check: stale rows after a key move.
8. Snapshot-to-stream handover: create the slot before the snapshot; apply the overlap by position. A slot made after it misses the commit between. Check: commit during the snapshot, compare.
9. A slot pins every WAL byte written while unread: `safe_wal_size` NULL at `max_slot_wal_keep_size = -1`. No cap fills the primary's disk; a cap invalidates the slot and forces a re-snapshot. Cap at WAL bytes per hour times the tolerated outage; alert before it. Check: retained bytes against the cap.
10. Files: identity is (path, size, checksum); a name-keyed ledger skipped a corrected re-drop. Completeness by manifest, not files present. Rename as commit only where rename is atomic. Check: ledger key columns.
11. APIs: offset paging lost id 11 when id 5 was deleted between pages; keyset lost none. Use keyset or a snapshot token; restart an expired cursor from the last committed key; deletes need a key diff. Check: delete during paging.
12. Quarantine only row-local failures on unordered sources. On an ordered change stream a skipped event corrupts that key's history: stop the partition. Check: drill undecodable case.
13. History from the log keeps every version; a daily snapshot keeps the last per day. Snapshot only where the source cannot replay. Check: versions per key from both.
14. A column added with a default decodes as BEGIN and COMMIT only: no row event. Ship the target backfill in the same change. Check: target nulls after the DDL.
15. One source transaction over two tables decodes under one xid: apply on transaction boundaries, or accept torn reads and reconcile. Check: xids per applied batch.
16. Freshness is source lag + cadence + p95 run + publish + consumer cache. Cut the largest measured term first: halving cadence saves cadence/4 on average and doubles commits per day (144 at 10 minutes). Check: each term measured.

## Forks to measure
- Lookback: arms from the measured gap; metric rows missed, then re-read factor; a tie keeps the shorter lookback.
- Write path: merge against changed-partition overwrite at 1x and 10x; runtime and files rewritten; a tie keeps overwrite.
- Cadence: freshness met against commits per day; a tie keeps the slower cadence.

Protocol: `pipeline-change`.

## Checklist
- [ ] Extract names its position column; lookback from a measured commit gap, re-read factor stated
- [ ] Cursor advances in or after the sink commit
- [ ] CDC test on the build's entry point fails an event-time copy; count identity printed
- [ ] Zero rows hold the unchanged-value marker; count equals distinct keys after every merge
- [ ] Overwrite covers old and new partitions of changed keys
- [ ] Slot created before the snapshot; retained bytes alerted under the cap
- [ ] File ledger keyed on path, size and checksum; manifest checked
- [ ] Ordered streams stop on a bad event
- [ ] `rg -n '^\s*(#|--|"""[^)",])' <files written>` prints nothing

## References
[Worked example](references/worked-example.md), [failure modes](references/failure-modes.md), [patterns](references/patterns.md), [design worksheet](assets/templates/ingestion-decision.md). Run `python ${CLAUDE_SKILL_DIR}/scripts/cdc_apply_drill.py`, `scripts/mutate.py` and `scripts/lookback_cost.py`.
