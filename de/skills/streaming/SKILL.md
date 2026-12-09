---
name: streaming
description: Decide whether to stream, then offsets, ordering, lateness, DLQ and replay. Use for Kafka, Kinesis, Structured Streaming or Flink work.
---
# Streaming

Decides whether a job streams and how each record lands once, in key order, replayably. Replay invariant, side-effect keys: `de-design-principles`. Quarantine or not: `pipeline-design-patterns`. Tolerated share: `data-quality`.

## Refuse
- A stream for a reader on a fixed refresh. Lifts when the batch arm of the fork misses the need, or the output is an action.
- "Exactly once" with no sink mechanism named. Lifts with rule 1's mechanism and its crash test.
- A DLQ without a replay command and a breaker. Lifts for a topic nothing keeps state from.

## Rules
1. Effectively-once is a sink property: write the source position in the data transaction, or write idempotently on an event id the producer mints before its first send, never the offset or a `uuid4()` on read (a migrated topic doubled 11 of 11 rows on the offset key). Offset committed before the write: the crashed batch is lost (3 events); after it, into an increment: added twice. Flip: Kafka to Kafka, where transactions cover offsets and output. Check: kill between write and commit, restart, `reconcile` exits 0.
2. Upserts of keyed state carry a version guard, `do update ... where excluded.version > t.version`, on a version the source assigns per key, never event time (ties, skew) or offset (not comparable across partitions). Without it a redelivery, replay, DLQ re-inject or out-of-order send moves state back (o-3 from version 3 to 2). Count the keys an unguarded writer already moved back before changing it; report them with the repair. Flip: append-only facts deduped on event id. Check: `reconcile --state` reports 0 regressed; an older event replayed leaves the row.
3. A non-idempotent write (increment, append) is fenced: `update offsets set next = :n where partition = :p and next = :expected` in the data transaction, abort on zero rows. Unfenced, a consumer that outlived its session lands its batch after the new owner did (+1,000). Flip: rule 2 writes absorb the zombie.
4. Producer defaults differ by client: kafka-python 2.0.2 sends `acks=1`, `retries=0`, no idempotence, so a leader change loses records silently. Set acks, idempotence and delivery timeout in every client.
5. Dead-letter only deterministic failures; stop on transient ones (timeout, database error): a record parked for a blip counts as handled to `reconcile` and is never replayed (1 of 12 lost). A DLQ breaks per-key order: on state topics park the key (its later events follow it) or rely on rule 2. Key DLQ writes on event id: a restart between DLQ write and offset commit wrote it twice.
6. A breaker stops the consumer at `dlq-cap <rate> <W>` dead letters in the last W records, rate = dead letters / records consumed, measured on the history at hand, never copied: a cap from a rate 100 times too low halts normal traffic. A schema break is not bad rows: without a breaker 300 of 1,000 records went to the DLQ and the job ran on.
7. A sink that dedups on (writer id, batch number) gets a new writer id per checkpoint: batch numbers restart at 0 and every batch up to the old mark is skipped silently (6 of 6 rows). Check: the writer id carries the checkpoint generation.
8. `auto.offset.reset=earliest` on a group's first start only, then `none`: once group offsets expire, `earliest` reprocesses the topic and `latest` skips the gap, silently. Flip: a sink-stored position (rule 1) ignores the group.
9. Allowed lateness is a percentile of measured `ingest_time - event_time`, picked by the cost of a miss (p99.9 when a late row is money); later rows take a counted path. State = keys per window x open windows x bytes per key, open windows = (window + lateness) / slide; a buffering join: events x bytes per event.
10. An engine that takes the minimum watermark over partitions (Flink's Kafka source) holds every window open while one partition is silent: all 10 stayed open. An idleness timeout closes them; that partition's rows on wake-up arrive late and are counted. Flip: one watermark per query (Structured Streaming).
11. Checkpointed engines (Structured Streaming, Flink) own their offsets: a group reset replays nothing. Replay from a new checkpoint or group with explicit start offsets into a shadow target, diff, swap (`pipeline-change`).
12. Retention >= detection + fix + catch-up, catch-up = backlog / (replay rate - ingest rate). Replay at or below ingest never drains; measure the rate into a shadow sink.
13. Lag per partition in time, `now - timestamp(record at committed offset)` when log end > committed, else 0; alert on the max, never the sum. A dead consumer on a quiet partition reads 0: produce a heartbeat per partition per minute and alert on its age.
14. `max.poll.records <= 0.5 x max.poll.interval.ms / p99 sink ms per record`; the half absorbs a sink at 2x its p99. Past it the group rebalances mid-batch and the old member becomes rule 3's zombie.
15. An open transaction pins the last stable offset (LSO): every read-committed reader of that partition stalls while the producer looks healthy. Alert on log end minus LSO.
16. Offsets are not row counts on transactional or compacted topics (markers, compaction gaps): `reconcile` scans read-committed (partition, offset, event id).

## Forks to measure
- Batch or stream: largest scheduled interval under the need against a micro-batch on one replayed day; p95 freshness, engine seconds; tie to batch. `freshness_fork.py`.
- Park the key or guard the version for a dead-lettered head; rows held back; tie to the guard.
Protocol: `pipeline-change`.

## Checklist
- [ ] Crash between write and commit, restart: `reconcile` exits 0
- [ ] Older-event replay leaves the row; stale writer aborts; keys already moved back counted in the reply
- [ ] DLQ unique on event id; replay twice is a no-op; the normal log passes and a 30-percent-broken one exits non-zero
- [ ] Lateness percentile query, late-row counter; silent-partition test closes windows and counts wake-up rows
- [ ] Reset `none` after first start; writer id per checkpoint
- [ ] Alerts: max partition time lag, heartbeat age, last-stable-offset gap; retention from `catch-up` with the measured replay rate
- [ ] Batch-or-stream fork record with both arms
- [ ] Each guard's test seen red with the guard removed, named in the reply
- [ ] `grep -nE '(^|\s)#|"""' <files you wrote>` prints nothing; reasons go in the reply

## References
[Worked example](references/worked-example.md). [Failure modes](references/failure-modes.md).

```
python ${CLAUDE_SKILL_DIR}/scripts/stream_sim.py reconcile SINK.db
python ${CLAUDE_SKILL_DIR}/scripts/stream_sim.py reconcile SINK.db --state orders --key order_id --version version
python ${CLAUDE_SKILL_DIR}/scripts/freshness_fork.py --interval 900 --interval 60 --need-s 1200
```
