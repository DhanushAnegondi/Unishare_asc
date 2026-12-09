---
name: hld-principles
description: "High-level design: NFR table, sizing, batch vs streaming, failure table, one-way-door ADRs. Use before choosing tech or changing a platform boundary."
---

# HLD principles for data platforms

## Rules

1. Write the requirements table before any component. No row may be blank; write `unknown, assumed X, confirm by <who>` instead. Label each value `measured`, `cited`, or `inferred`.
2. Size before choosing tech: rows/day, bytes/row, daily GB, 3-year GB, peak events/s (peak = 3-10x average unless measured), read QPS, cost/month. Show the arithmetic.
3. Choose batch vs streaming from the freshness SLA. Freshness >= 15 min: batch or micro-batch. 1 min to 15 min: incremental or micro-batch. < 1 min with a real consumer who acts on it: streaming. A streaming choice names the consumer and the decision they make in that window.
4. Name the consistency model per dataset: exactly-once effect (at-least-once delivery + idempotent write), eventual, or snapshot-consistent. State the staleness a reader can see.
5. Each component gets a failure row: what breaks, detection, blast radius (which datasets and consumers go stale or wrong), recovery, and RTO/RPO. Replay from immutable raw is the default recovery.
6. Keep raw immutable and append-only; derive everything else from it, so replay rebuilds any layer.
7. Separate storage from compute. Data in object storage in an open format; engines are replaceable. A design that couples data to one engine needs a written reason.
8. Partition and cluster by the dominant filter (usually event date), target 128 MB-1 GB files, and state the 3-year partition count. Never partition on a high-cardinality key.
9. Security is a design input: least-privilege roles per layer, encryption at rest and in transit, PII columns classified at ingestion (tag, then mask or tokenize in curated), column-level lineage captured by default, secrets from a secret manager.
10. Observability and cost are requirements: every pipeline has a freshness check, a volume check, an owner, and a cost-per-run estimate. A design without a cost ceiling is incomplete.
11. Classify every decision as one-way door (table format, partition scheme, public contract, vendor lock, PII handling) or two-way door (orchestrator task layout, internal naming). One-way doors need an ADR and `agent-council`; two-way doors proceed.
12. Design it twice: write two structurally different designs (different data flow or storage model, not parameter tweaks), compare them against the NFR table, choose, and record the loser and why in Alternatives.
13. Build vs buy: buy commodity (ingestion connectors, orchestration, catalog); build only what encodes your domain. Compare 3-year total cost with on-call hours, not license price.
14. Draw the architecture diagram through `results-capture`; no diagram, no HLD.

## NFR table (copy into every HLD)

| Dimension | Value | Evidence |
|---|---|---|
| Freshness SLA (source event to queryable) | | |
| Query latency (p95, per consumer class) | | |
| Volume now / growth per year | | |
| Availability and RTO/RPO | | |
| Consistency / correctness bar | | |
| Retention and deletion (legal, GDPR/CCPA erasure) | | |
| Compliance and PII classes | | |
| Cost ceiling per month | | |

## Defaults

| Decision | Default | Deviate when |
|---|---|---|
| Processing | Batch / incremental on schedule | Freshness SLA < 1 min with an acting consumer |
| Streaming | Kafka-compatible log + Flink or Spark Structured Streaming, write to Iceberg | Managed equivalent already exists in the org |
| Storage | Object store + Apache Iceberg (v2, v3 where the engine supports it) | Single-team, < 1 TB, SQL-only: managed warehouse is simpler |
| Warehouse vs lakehouse | Lakehouse when multiple engines, ML/files, or > 10 TB; warehouse for BI-only, small team, low ops budget | Both: lakehouse core + warehouse serving marts |
| Layers | raw (immutable) -> staged (typed, deduped) -> curated (modeled) -> serving | Tiny single-source flows may skip staged |
| Architecture | Kappa-leaning: one code path, replay from log or raw | Never Lambda (two code paths) as a starting point |
| Orchestration | Airflow 3 / Dagster, assets over tasks | Event-driven only flows: native triggers |
| Transform | dbt 1.8+ for SQL, Python for non-SQL logic | |
| Catalog | Iceberg REST catalog with RBAC | |

## Do / Don't

| Do | Don't |
|---|---|
| Size first, then pick a tool | Pick Spark/Flink/Kafka, then find a workload |
| Stream because someone acts on seconds-old data | Stream because it sounds modern |
| Make writes idempotent (merge by key, overwrite partition) | Rely on exactly-once from the transport alone |
| Cap blast radius: per-domain buckets, roles, schedules | One shared job or role for every source |
| Decide retention and erasure at design time | Bolt deletion on after launch |

## HLD doc template

1. Context: problem, who asks, current state (5 lines).
2. Goals / Non-goals: measurable goals; explicit non-goals.
3. NFR table (above), with sizing arithmetic beneath it.
4. Architecture diagram (`results-capture`) plus one-line responsibility per box.
5. Components: owner, tech, interface in/out, scaling unit.
6. Data flow: source -> layers -> consumers, with grain, keys, partitioning, and contracts at each hop.
7. Failure modes: table per rule 5.
8. Security and governance: roles, PII classes, lineage, retention.
9. Alternatives: the second design, plus build-vs-buy, with the NFR comparison.
10. Risks and one-way doors: each with mitigation and an ADR link.
11. Rollout: shadow run, backfill plan, reconciliation against old output, cutover criteria, rollback trigger.

## Checklist

- [ ] NFR table complete, every value labeled measured/cited/inferred
- [ ] Sizing arithmetic shown; 3-year volume and cost estimated
- [ ] Batch/stream choice traced to the freshness SLA and a named consumer
- [ ] Two structurally different designs compared; loser recorded
- [ ] Failure table covers every component, with blast radius and recovery
- [ ] One-way doors listed with ADR/council reference
- [ ] PII, retention, erasure, least-privilege addressed
- [ ] Diagram produced via `results-capture`
- [ ] Rollout has reconciliation and rollback trigger

## Reusable resources

Adapting to a project: read [decision guidance](references/architecture-decisions.md), copy the [worksheet](assets/templates/architecture-decisions.md) into its tracked artifacts with real inputs. Unrun checks stay unverified; project versions and constraints win.

Read [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) before review.

## Sources

DAMA-DMBOK 2; Kleppmann and Riccomini, Designing Data-Intensive Applications (2nd ed.); Apache Iceberg spec (v2/v3); Kimball Group, The Data Warehouse Toolkit; Ousterhout, A Philosophy of Software Design (design it twice); Google SRE Book (SLOs, error budgets); Amazon "one-way and two-way doors" (shareholder letter, 2015).
