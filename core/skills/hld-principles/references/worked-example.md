# Worked example: HLD for payments change capture into the lakehouse

Versions assumed: PostgreSQL 16 source, Debezium 3.x Postgres connector (`pgoutput`), Kafka-compatible managed cluster already run by the platform team, Apache Iceberg 1.10 tables (format v2; v3 noted where it changes a decision), Spark 3.5 SQL for the hourly merge, Airflow 3 asset scheduling, Iceberg REST catalog. All numbers below are the example's inputs, labelled as rule 1 requires.

## 1. Context

Finance closes revenue daily from a nightly full export of `payments` (Postgres 16, 1.9B rows). The export takes 3h10m and finishes after the 06:00 UTC close twice a month. Risk ops wants an hourly chargeback rate. Status transitions (`authorized -> captured -> refunded`) inside the same night collapse into the final state, so finance cannot answer "captured but not settled at 23:59" questions.

## 2. Goals / non-goals

- Goal: `revenue_daily` for D-1 queryable by 05:30 UTC on 99% of days (rolling 30).
- Goal: `payments_current` queryable within 75 min of the source commit (p95).
- Goal: every status transition retained in immutable raw.
- Non-goal: sub-minute fraud scoring (owned by the risk service on its own stream).
- Non-goal: changing the Postgres schema or the payments service.

## 3. NFR table and sizing

| Dimension | Value | Evidence |
|---|---|---|
| Freshness SLA | `payments_current` p95 <= 75 min; `revenue_daily` D-1 by 05:30 UTC | cited: finance close runbook, risk ops request RISK-88 |
| Query latency | Dashboard p95 < 5 s on 90-day range | cited: BI team standard |
| Volume now / growth | 2.5M payments/day, 2.2 changes per payment; +40%/year | measured: `pg_stat_user_tables` `n_tup_ins`/`n_tup_upd` deltas over 30 days; growth inferred from 2024-2026 trend |
| Peak | 10x average; worst measured hour 7.8x (Black Friday 2025) | measured: payments service request metrics |
| Availability, RTO/RPO | RTO 4 h for curated; RPO 0 for raw (no lost change events) | cited: finance controls (SOX evidence) |
| Consistency bar | Revenue equals source sum per day to the cent; no double-counted capture | cited: finance controls |
| Retention and deletion | Raw 7 years; erasure of `billing_email` within 30 days | cited: legal retention schedule; erasure SLA unknown, assumed 30 days, confirm by privacy office |
| Compliance and PII | No PAN (PSP tokenizes); `billing_email` is contact PII; `customer_id` pseudonymous | measured: column scan of `payments` |
| Cost ceiling | $1,500/month incremental | cited: platform budget FY27 |

Sizing (rule 2):

```text
changes/day    = 2.5M payments x 2.2                 = 5.5M events/day
average rate   = 5.5M / 86,400 s                     = 64 events/s
design peak    = 64 x 10                             = 640 events/s
Kafka bytes    = 5.5M x 450 B (Avro, measured sample) = 2.5 GB/day
Kafka retained = 2.5 GB x 7 days x RF 3              = 52 GB
raw Iceberg    = 5.5M x 120 B (zstd Parquet)         = 0.66 GB/day
raw 3 years    = 0.66 x 365 x (1 + 1.4 + 1.96)       = 1.05 TB
curated rows   = 2.5M/day new, 200 B/row             = 0.5 GB/day (0.98 GB/day in year 3)
curated 3 yrs  = 0.5 x 365 x 4.36                    = 0.80 TB
partitions     = one per day, 3 x 365                = 1,095 per table; 0.5-1 GB each
```

640 events/s does not need Kafka for throughput. The log is chosen for capture correctness (every transition and every hard delete), which the ADR below records.

Cost per month (inferred, year 3 storage): Kafka Connect, 2 workers, $250; topic storage 52 GB at $0.10/GB-month, $5; hourly merge, 720 runs at $0.40, $288; daily compaction, $30; S3 storage 1.85 TB at $0.023/GB-month, $43; S3 requests, $20. Total about $640, under the $1,500 ceiling.

## 4. Architecture (planned topology)

```mermaid
flowchart LR
  pg[(Postgres 16 payments)] -->|pgoutput slot| dbz[Debezium 3.x on Kafka Connect]
  dbz -->|Avro, key payment_id| topic[[pg.payments.payments, 6 partitions, 7 d]]
  topic --> sink[Iceberg Kafka Connect sink, commit 5 min]
  sink --> raw[(raw.payments_cdc, append-only)]
  raw --> merge[hourly Spark MERGE, Airflow asset]
  merge --> cur[(curated.payments_current)]
  cur --> rev[daily revenue_daily build 05:00 UTC]
  cur --> bi[risk ops dashboard]
  rev --> fin[finance close]
```

Render and inspect this through `results-capture` before review; until the pipeline runs, the diagram is labelled planned.

## 5-6. Components and data flow

| Component | Owner | Interface in / out | Scaling unit |
|---|---|---|---|
| Debezium connector | data platform | WAL via slot `dbz_payments` / Avro change events, key `payment_id` | 1 task (Postgres connector is single-task) |
| Iceberg sink | data platform | topic / `raw.payments_cdc` commits every 5 min | connector tasks = topic partitions |
| Hourly merge | payments data team | `staged.payments_changes` (typed view over raw) by `_ingested_at` window / `curated.payments_current` | Spark executors |
| `revenue_daily` | finance analytics | curated + completeness gate / one row per day, currency | dbt model |

Raw grain is one change event, key (`payment_id`, `source_lsn`), partition `day(_ingested_at)`: the merge filters on the ingest window, and a `source_ts` bound would silently drop events delivered late after a connector outage. Curated grain is one row per `payment_id`, identity partition on the immutable `created_date`, sorted by `status`. Curated uses `write.merge.mode = merge-on-read` because refunds and chargebacks update payments up to 120 days old: copy-on-write would rewrite a full day file for each late update. Move to v3 deletion vectors when every reader engine supports v3.

Consistency per dataset (rule 4):

| Dataset | Model | Staleness a reader sees |
|---|---|---|
| `raw.payments_cdc` | at-least-once; duplicates after connector restarts | up to 5 min plus connector lag |
| `curated.payments_current` | exactly-once effect: merge keyed by `payment_id`, applied only when `source_lsn` is newer | up to 65 min, p95 |
| `revenue_daily` | snapshot-consistent as of the D-1 completeness gate | 1 day, fixed cutoff |

The merge, with the partition column in `ON` so Iceberg prunes the target:

```sql
merge into curated.payments_current as t
using (
    select payment_id, created_date, status, amount_cents, source_lsn, source_ts, op
    from (
        select c.*, row_number() over (
            partition by payment_id order by source_lsn desc, kafka_offset desc
        ) as change_rank
        from staged.payments_changes as c
        where c._ingested_at >= :window_start and c._ingested_at < :window_end
    ) as ranked
    where change_rank = 1
) as s
on t.payment_id = s.payment_id and t.created_date = s.created_date
when matched and s.op = 'd' and s.source_lsn > t.source_lsn then delete
when matched and s.source_lsn > t.source_lsn then update set
    status = s.status, amount_cents = s.amount_cents,
    source_lsn = s.source_lsn, source_ts = s.source_ts
when not matched and s.op != 'd' then insert
    (payment_id, created_date, status, amount_cents, source_lsn, source_ts)
    values (s.payment_id, s.created_date, s.status, s.amount_cents, s.source_lsn, s.source_ts)
```

Under Postgres's default `REPLICA IDENTITY`, a delete event carries only the primary key, so `staged.payments_changes` fills `created_date` for `op = 'd'` from `payments_current` by `payment_id`; without that, the `on` clause never matches a delete. Parameters bind through `spark.sql(query, args={...})` (Spark 3.4+). Ordering is by source LSN, never by arrival or `updated_at`, because a reconnect can redeliver older events after newer ones.

## 7. Failure modes (rule 5)

| Component | What breaks | Detection | Blast radius | Recovery | RTO / RPO |
|---|---|---|---|---|---|
| Postgres slot | Connector stops; slot retains WAL; primary disk fills | `pg_wal_lsn_diff(pg_current_wal_lsn(), restart_lsn)` from `pg_replication_slots` > 20 GB alert | Payments service outage (production, not only analytics) | `max_slot_wal_keep_size = 50GB` caps WAL; slot then invalidates and Debezium re-snapshots via an incremental snapshot signal | 4 h / 0 for raw after re-snapshot |
| Primary failover | Logical slot not on the new primary (PG 16 has no failover slots) | Connector error `replication slot "dbz_payments" does not exist` | Raw gap from failover until re-snapshot | Recreate slot, incremental snapshot of `payments`; daily count reconciliation proves the gap closed | 4 h / 0 |
| Debezium / Connect | Task FAILED on a schema change | Connect REST `GET /connectors/payments/status`; freshness check on raw | Raw and curated stale; revenue gate holds the D-1 build | Fix schema compatibility, restart task from stored offset | 2 h / 0 |
| Topic | Retention passes while the sink is down > 7 days | Sink consumer lag age > 24 h alert | Events lost from Kafka | Re-snapshot from source; raw stays authoritative for older history | 4 h / 0 |
| Iceberg sink | Duplicate commit after restart | Duplicate (`payment_id`, `source_lsn`) count in raw > 0 | None downstream: merge dedups | Nothing; tolerated by design | n/a |
| Hourly merge | Job fails or overruns 60 min | Airflow asset freshness; run duration / interval > 0.7 | `payments_current` and dashboard stale | Rerun the window; merge is idempotent | 1 h / 0 |
| `revenue_daily` | Built on incomplete raw | Gate: raw max `source_ts` >= D 00:00 + 15 min and source count matches | Finance close wrong | Gate blocks the build; rebuild D-1 from curated | 4 h / 0 |

## 8. Security and governance

- `billing_email` is excluded at capture (`column.exclude.list`), so raw never holds it and erasure needs no raw rewrite; `customer_id` stays pseudonymous and is tagged `pii:indirect` in the catalog.
- Roles: connector writes raw only; merge role reads raw and writes curated; BI role reads curated and `revenue_daily` only.
- Lineage: OpenLineage events from Spark and Airflow; column-level for curated.
- Retention: raw snapshots expire after 7 days (time travel), data files kept 7 years per the schedule.

## 9. Alternatives (rule 12) and build vs buy (rule 13)

Design B: hourly `updated_at` high-water-mark extract from the read replica, Parquet to raw, same merge downstream.

| NFR | A: log-based CDC | B: hourly extract |
|---|---|---|
| Every transition retained | yes | no: transitions within an hour collapse |
| Hard deletes (purge job, about 200/day, measured) | captured as `op = 'd'` | missed |
| Freshness p95 | 65 min (merge-bound) | 75 min |
| Correctness dependency | WAL order | `updated_at` maintained by every writer: unknown, assumed not, confirm by payments team |
| Operational load | slot and connector on-call | none new |
| Cost/month | ~$640 | ~$400 |

Build vs buy: a managed CDC vendor quote was $2,100/month (cited, procurement 2026-10), above the ceiling; 3-year on-call estimate for self-run Debezium is 2 h/month (inferred from the platform team's existing Connect fleet). Self-run on the existing cluster wins.

## 10. ADR (filled from `assets/templates/architecture-decisions.md`)

```markdown
# Architecture decision: capture payments by log-based CDC
Audience and outcome: finance close and risk ops; first slice is raw.payments_cdc plus payments_current.
System boundary/external dependencies: Postgres 16 primary (slot), shared Kafka cluster, Iceberg REST catalog.
Constraints: freshness 75 min p95; RPO 0 for change events; $1,500/month; no payments schema change.
Diagram source/rendered evidence: docs/hld/payments-cdc.mmd; planned.

| Option | Meets constraints? | Integrity/recovery tradeoff | Operating cost | Evidence/unknowns |
|---|---|---|---|---|
| Simplest feasible: hourly updated_at extract | No: misses hard deletes and intra-hour transitions | Replay can only rebuild states that were extracted | ~$400/month | updated_at discipline unknown |
| Log-based CDC (chosen) | Yes | Raw holds every committed change; slot can endanger the primary | ~$640/month | Slot WAL growth bounded by max_slot_wal_keep_size |

Decision and rejected-option reason: CDC. Door type: one-way, because history that raw never captured cannot be backfilled later; switching from extract to CDC in a year leaves that year without transitions.
Failure domains and publication boundary: Postgres primary (slot), Connect cluster, Iceberg commit per table; publication boundary is the Iceberg snapshot of payments_current.
Migration/rollback or reversal cost: keep the nightly export for 30 days; rollback = repoint revenue_daily to the export.
Spike needed and acceptance threshold: 48 h on staging with a replayed Black Friday hour; slot lag < 1 GB, merge < 20 min.
As-built differences and review date: unverified until the spike; review 2027-01-15.
Council: one-way door, reviewed through agent-council before build.
```

## 11. Rollout

1. Shadow: CDC path runs 14 days beside the nightly export.
2. Reconcile daily: `count(*)`, `sum(amount_cents)` by `status` and day, plus symmetric `except` on (`payment_id`, `status`, `amount_cents`) between curated and the export. Cutover when 14 consecutive days show zero difference.
3. Backfill history: Debezium incremental snapshot of all 1.9B rows (chunked by primary key, `incremental.snapshot.chunk.size`), streaming continues meanwhile; the per-day reconciliation in step 2 is the ledger.
4. Rollback trigger: any day with a non-zero revenue difference after cutover repoints `revenue_daily` to the export within 1 h.

Checked: ran the sizing and cost arithmetic in Python 3.13; the SQL, Mermaid and connector settings were not run (no Spark, Kafka or Postgres here).
