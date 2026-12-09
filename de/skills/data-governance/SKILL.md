---
name: data-governance
description: PII, access, retention and erasure that hold in every layer, snapshot and backup. Use when personal data, grants, retention or deletion change.
---
# Data governance

Decides where personal data lives, who reads it, how long each copy is held and how erasure reaches every copy. Grants and row-security DDL: `db-development`; rule forms and gates: `data-quality`.

## Refuse
- Personal columns in a conformed dimension every mart joins. Lifts when every reader of a joining mart holds their grant.
- A masking view over a table the same role can select. Lifts once the base grant is revoked (rule 7).
- "Anonymised" output with a stable token (hash, keyed hash, surrogate key) another dataset joins on. Lifts when the token is dropped and each group meets a stated minimum count.
- Retention no scheduled drop or delete enforces, checked by the oldest row's age. Lifts when `retention_check.py` fails the scheduled run.
- Production personal data in dev, CI or fixtures. Lifts when that copy is a store-table row with an erasure path.

## Rules
1. Classify every contract column `personal`, `sensitive` or `none`; CI fails an unclassified curated column, because a schema with default privileges grants each new table to consumers at creation. Raw and staging take the source's class. Check: CI diff of `information_schema.columns` against the contract.
2. Erase through a ledger every rebuild anti-joins, or a per-subject key that is destroyed: a delete in curated returns with the next rebuild from raw, and a restore is a rebuild. The key wins when raw must outlive the deadline; it costs a key lookup per row read. The ledger holds subject key and date, never erased values, or it is a personal store that never expires.
3. Erasure is done when a query returns zero for the subject in every store: raw, staging, curated, rejects, quarantine, dead-letter topics, snapshots, time travel, backups, logs, dev clones. A store that cannot be rewritten is erased by expiry, its held-until date on the proof; one neither zero nor expiring by the deadline leaves the erasure open, an owner decision. Check: a proof file kept with the ledger, free of identifiers, one line per store: query, rows, identifier byte hits, held-until, verdict: `erasure_proof.py` prints it from the store table. A proof only in a reply is gone at audit.
4. A deleted row stays in the file until reclaimed: SQLite free pages (`secure_delete` off) and the Postgres heap until vacuum. A file copy, volume snapshot or physical backup taken between holds the subject with zero rows visible; clone from a rebuilt file or a logical export. Check: byte scan of the copy.
5. A copy that only expires (snapshot, backup, time travel, log, ledgered raw) keeps retention at most deadline minus job lag, since a copy taken just before the job holds the subject for its full retention, and at least the recovery window if restores read it. When these cross the owner decides; `retention_check.py` prints the conflict.
6. Pseudonymise with a keyed hash, key outside the warehouse: an unkeyed email hash rejoins any email list hashed the same way. A keyed hash still joins every table hashed with that key, so it is pseudonymous, not anonymous. Unkeyed suits change detection on values naming nobody.
7. Grant per layer: raw and staging to pipeline roles, curated to consumers, personal columns by column grant, or a view read instead of the base table when readers need a partial value. Prove it by a query run as the low-privilege role: base denied, view masked. A leftover base grant returns plain values beside the view.
8. Rejects, quarantine and dead-letter topics hold the worst rows, often the full payload: classify, restrict, expire and erase them like the source, unless they keep only keys and the reason.
9. Read lineage recursively before a change, backfill or deprecation: one hop of `view_column_usage` misses a view on the reading view. Run it as the owning role; a reader role gets an empty list, not an error. Outside the database, grep job code for the column. Query: `assets/downstream.sql`.

## Forks to measure
- Erasure path: ledger against per-subject key. Gate: every store zero or held within the deadline after the next rebuild; then rebuild time and key rows. Tie: ledger.
- Column protection: column grant against masking view. Gate: the low-privilege query; then objects kept. Tie: column grant.

## Checklist
- [ ] CI diff of curated columns against the contract classes is green.
- [ ] Store table lists every copy with retention, erasure path (rebuilt, rewritten, expired) and owner.
- [ ] Proof file after the next full refresh: each store zero, held until within the deadline, or open for the owner.
- [ ] Ledger, proof file and clones pass a byte scan for the identifiers.
- [ ] `retention_check.py` exits 0 on the production policy.
- [ ] Low-privilege query log: base table denied, view masked.
- [ ] Downstream list for a changed column comes from `assets/downstream.sql`.
- [ ] Files you wrote hold no comment (`#`, `--`, inline) or docstring: grep first; reasons go in the reply.

## References
- [references/worked-example.md](references/worked-example.md): three erasure arms and the retention check.
- [references/failure-modes.md](references/failure-modes.md), with repros.
- `erasure_proof.py` and `retention_check.py` take a store table like `assets/retention-policy.json`; `erasure_drill.py` runs the worked example.
