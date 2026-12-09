# Worked example: an orders consumer that skips bad records, and whether it should stream at all

Rule numbers refer to [SKILL.md](../SKILL.md). Scripts: [stream_sim.py](../scripts/stream_sim.py),
[freshness_fork.py](../scripts/freshness_fork.py). Every number below is the output of the command above it.

## Situation

Topic `orders`, keyed by order id, three partitions. The consumer keeps one row per order (latest version) and
running totals per order. A malformed record stopped one partition; the ask was "skip bad records and let ops replay
them once fixed". The log in the drill: 12 events for 4 orders, versions 1 to 3, event `e-07` (order `o-3`,
version 2) malformed, partition 0 empty.

## The consumer, case by case

```
python scripts/stream_sim.py
```

Each case runs the safe arm and the unsafe arm on the same log; the script exits 0 only when every unsafe arm fails
its check, so the detector is tested with the pipeline.

| Case | Unsafe arm | Measured | Safe arm | Measured | Rule |
|---|---|---|---|---|---|
| `loss_on_crash` | group offset committed, then crash before the write | 3 events lost | commit after the write | 0 lost | 1 |
| `duplicate_on_crash` | increment, crash before the group commit | totals +1,000 | offset row in the data transaction | +0 | 1, 3 |
| `zombie` | stale consumer writes after the new owner | totals +1,000 | fenced offset row | write aborted, +0 | 3 |
| `replay_regression` | fixed `e-07` replayed into a blind upsert | `o-3` at version 2 | version guard | `o-3` stays at 3 | 2 |
| `transient_dead_lettered` | a lookup times out once and the consumer dead-letters the record like a bad payload | 1 of 12 events parked, 11 applied, `reconcile` reports 0 lost | stop on the transient error, restart | 12 applied, 0 parked | 5 |
| `dlq_duplicate` | crash after the DLQ write, DLQ not unique | 2 rows for `e-07` | DLQ unique on event id | 1 row | 5 |
| `offset_dedup_key` | same events replayed from a 4-partition copy, dedup on offset | 11 duplicated | dedup on event id | 0 | 4 |
| `writer_id_reuse` | new checkpoint, same writer id | 6 of 6 new rows skipped | writer id per checkpoint | 0 lost | 7 |
| `schema_break` | 30 percent of 1,000 records broken, no breaker | 300 dead-lettered, 1,000 consumed, exit 0 | breaker at `dlq-cap` 5 per 1,000 (rate 1e-4 assumed) | stopped at record 12 | 6 |
| `idle_partition` | partition 2 silent, no idleness | 0 windows closed | idleness 60 s | 9 closed, 1 late, 121 of 121 counted | 10 |
| `dead_consumer_lag` | dead consumer, no traffic | lag 0 s | heartbeat every 60 s | lag 540 s at minute 10 | 13 |

The replay decision for `e-07`: its order already holds version 3, so the replay must be a no-op on state and the
DLQ row must exist once. Parking the key was not run as an arm; the guard is the default until a
measured fork says otherwise.

The breaker cap is a function of the poison rate and the window. Here the rate is an assumption (1 in 10,000) and the window 1,000 records; on a real consumer the rate is dead letters over records consumed on the log at hand, and a cap taken from a rate 100 times too low (rule 6) trips on normal traffic:

```
python scripts/stream_sim.py dlq-cap 0.0001 1000
{"cap": 5, "window": 1000}
python scripts/stream_sim.py dlq-cap 0.01 1000
{"cap": 29, "window": 1000}
```

Retention for a two-day outage at 3,000 events/s in and 9,000 events/s of replay capacity:

```
python scripts/stream_sim.py catch-up 3000 9000 172800
{"backlog": 518400000.0, "drain_hours": 24.0}
```

So retention is at least 2 days of outage, 1 day of catch-up and the fix time.

## Should it stream: one replayed day, scheduled batch against micro-batch

The only reader was an operations dashboard refreshed every 15 minutes; the stated need was "visible within 20
minutes". One generated day of 86,400 events (lognormal delays, seed 7; `--landed PATH` replays a CSV of `event_id, ingest_time, event_time`
from a real day), each arm loading only the rows that landed since its last run
into DuckDB on one thread:

```
python scripts/freshness_fork.py --interval 900 --interval 60 --need-s 1200
```

Three runs:

| Arm | Runs per day | Loaded | p95 freshness | Engine seconds, runs 1 / 2 / 3 |
|---|---|---|---|---|
| batch every 900 s | 96 | 86,400 | 854.2 s | 0.136 / 0.105 / 0.102 |
| micro-batch every 60 s | 1,440 | 86,400 | 57.0 s | 1.968 / 1.544 / 1.700 |

Both arms meet 1,200 s; the micro-batch costs about 15 times the insert seconds at the same rows, and the ranges do
not overlap, so batch wins with no tie rule needed. Engine seconds count insert time only: a consumer that is always on
adds 86,400 s of process time a day and an on-call that no arm here measures. The same run with `--need-s 120` picks the 60 s arm; with
`--need-s 30` it exits 1, which is the point at which a long-running consumer is worth its on-call.

The lateness percentiles came from the same generated day:

```
{"lateness": {"p99_s": 45.2, "p999_s": 115.5}, ...}
```

A late row costs a dashboard nothing, so a stream here would take p99 (45 s) and count the rest (rule 9).

## Ran and did not run

- Ran: every case above, the three fork runs, `dlq-cap`, `catch-up`, `reconcile --state` on six fixtures,
  `--landed` on a 10-row file, `tests/de/test_streaming.py` and one mutant per guard (each killed).
- Did not run: a Kafka broker, a schema registry, Structured Streaming, Flink or Kinesis. Rules 7, 8, 11, 14, 15 and 16
  rest on broker and engine behaviour that no repro here exercises; rules 10, 12 and 13 are models of the stated
  formula, not engine runs.
