---
name: de-design-principles
description: Decide retry unit, rebuild or incremental, cursor and version, replay, late data and layout. Use when designing or reviewing any pipeline.
---
# Data engineering design principles

Decides what every pipeline keeps: retry unit, rebuild or incremental, version column, late and deleted rows, layout. The skill that builds a mechanism owns its how: extract and write path `pipeline-design-patterns`, schedules `orchestration`, checks `data-quality`.

## Refuse
- CDC for a table a full extract reads inside its interval. Lifts when the read outgrows the interval or deletes show only in the log.
- A config factory for two sources. Lifts at the third source with the same cursor kind, delete model and landing.
- A semantic layer for one dashboard. Lifts when a second consumer computes the same metric.
- A lakehouse table format for one engine and one writer. Lifts when a second engine reads or writes it.
- Streaming when batch interval plus run time meets the consumer's action time. Lifts when the consumer acts faster: `streaming`.
- Comment lines or docstrings in files you write where the repo's code has none. Lifts where it has them; a limit goes in the reply.

## Rules
1. Unit of commit equals unit of retry. Name it per sink; a retry replaces exactly what the failed attempt could have written. List every crash point between durable state and progress marker; one ending "checkpoint ahead of data" loses up to the lookback silently. A backfill and the scheduled run both pass a check-then-insert and land a batch twice: claim the batch id under a unique constraint in the landing transaction. Flip: a sink that drops a repeated batch id. Check: kill after the first commit, retry, diff against one clean run.
2. Name the cursor column and the version column separately. The cursor picks what a run reads; the version picks which write wins and must rise per key across writers and across delete and re-insert: a log position or a global sequence; a per-row counter restarts at 1 and the guard rejects the re-inserted row for good. `updated_at = now()` is transaction start: a repricing transaction that began before a cancel and committed after it leaves the final row with the older stamp, and `s.updated_at > t.updated_at` rejects it for good. Flip: one writer that serialises its updates per row may use its stamp as both. Check: a two-session interleaving on the source engine.
3. A run is a function of its interval and landed input: no clock, no random, no unordered pick (tie-break form: `sql-standards`). Replaying an old interval leaves the target unchanged: the version guard rejects older rows; the checkpoint is `GREATEST(hwm, interval_end)`, never the data max, which a client clock stamping 2099 pushes past every skipped day. Read `[min(checkpoint, interval_start) - lookback, interval_end)`; `min` covers skipped runs. No interval passed: end it at the landing's batch marker, else the newest landed business day; count stamps past it. Compare totals in DECIMAL: DOUBLE sums change with row order. Check: rerun twice, `except all` both ways, metadata included.
4. Full rebuild is the default. Incremental only when the measured rebuild breaks the freshness slack (SLA minus upstream arrival) or the cost line (bytes scanned times price times runs per day), and only with a test that the increment over a window holding a late row and a hard delete equals a rebuild (`pipeline-testing`). Time both as the job runs, file-backed through commit: in memory the ranking flips. No slack stated: keep the rebuild; report runtime, rows per day and the day it breaks. An increment loses the nightly self-heal: schedule its diff against a rebuild; keep one full path behind a flag. Check: both runtimes from the job's storage.
5. Every source states how a hard delete arrives: log, tombstone, or a key diff against the full key set of one snapshot. A cursor never sees a deleted row. A key diff applies only from a snapshot newer than the last applied and leaves a tombstone; else a replayed old batch deletes newer keys or resurrects deleted ones. "It does not" goes in the contract. Check: deleted ids absent.
6. A lookback is a bet. Visibility lag (writer transactions, replica lag, clock skew) is a bound: `pipeline-design-patterns`. Event lateness is a distribution: `streaming`. Rows past it vanish unless reconciliation catches them: count and sum of an additive column taken on the source inside the extract snapshot, stored with the batch, compared after publish; a delta sends the interval to a correction run under a new batch version. Controls from the target compare it with itself. Check: per-batch delta zero or matched by a correction batch.
7. Late data after a period closes posts as a correction dated in the open period, carrying the original date: a rewrite changes a total a consumer already filed on, and its next reconciliation fails. Flip: no external reader of closed totals, restate in place with notice (`pipeline-operations`). Each fact table states its restatement window. Check: closed-period rows loaded after close sit in the correction path.
8. Raw is untyped and partitioned by arrival: event-time partitions rewrite an old partition per late event, and a client clock bug makes 1970 partitions. The typed layer counts failed casts per column per batch: a failed `TRY_CAST` is a silent NULL. Curated partitions by business date. Instants are UTC; civil time keeps local value and zone. A local-time cursor collides in the repeated autumn hour. Check: failed-cast count beside its threshold.
9. Dedup on the producer's event id. Business key plus event time merges two payments by one customer in one millisecond; same key and time with another payload is a conflict to count. Flip: no event id, dedup on a full-payload hash and count the merges. Check: (key, event time) groups with two event ids.
10. Partition only if partition bytes over file size reach the reader's parallelism and the dominant filter prunes in the plan. Copy-on-write: P(file untouched) = (1 - changed share)^rows_per_file; at 1% changed and 700 rows per file a spread update rewrites every file: cluster by the column that predicts updates, or merge-on-read. Write path: `pipeline-design-patterns`; Spark sizes: `spark-engineering`. Check: touched-file fraction per run.
11. Readers see all dependent tables or none: one transaction, a pointer swap, or a publish marker readers filter on. A fact committed before its dimension shows an orphan. Flip: facts with an unknown-member key tolerate dimension-first order. Check: orphans read between commits.
12. A rebuild from raw brings erased subjects back: `data-governance`.
13. A side effect outside the warehouse (CRM write, email) carries an idempotency key (target, record key, content hash) kept as long as the replay horizon; an older replay is refused, or it sends again. Check: key retention against the horizon.
14. A contract sits where ownership changes hands: the ingestion job's per-batch checks, kept with its code when the producer will not host them (`data-quality`). A breaking change (a new enum value under a consumer's CASE mapping lands in ELSE) ships only when lineage shows no reader of the column, or as a parallel column with a dated removal. Flip: producer and every consumer deploy together. Check: consumer list from lineage on the change.

## Forks to measure
- Rebuild against incremental: runtime and bytes read per run, then `except all` after 7 days of late rows and deletes; a tie keeps the rebuild.
- Write path on one real day: files rewritten over files in touched partitions; a tie keeps overwrite.
- Rows per file: touched fraction and the dominant query's scan time; a tie keeps the larger file.

Protocol: `pipeline-change`.

## Checklist
- [ ] Crash table covers every point between durable state and progress marker; rerun diff zero both ways, metadata included
- [ ] Cursor and version named; an interleaved-writer run keeps the final row
- [ ] Both runtimes from the job's storage; the equals-rebuild test fails on an after-max copy
- [ ] Delete path per source, deleted ids absent; reconciliation delta per batch from source controls
- [ ] Failed-cast count per column per batch
- [ ] Partition bytes and touched-file fraction per run
- [ ] Dependent tables publish in one step; idempotency keys outlive the replay horizon
- [ ] `rg -n '^\s*(#|--|"""[^)",])' <files written>` prints nothing

## References
[Worked example](references/worked-example.md), [failure modes](references/failure-modes.md), [design worksheet](assets/templates/integrity-boundaries.md). Run `python ${CLAUDE_SKILL_DIR}/scripts/replay_drill.py` and `scripts/rebuild_vs_incremental.py`.
