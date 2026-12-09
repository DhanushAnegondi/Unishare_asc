---
name: data-quality
description: Write rules that return violating rows, gate publish and reconcile to the source. Use when a table needs checks, thresholds or a contract.
---
# Data quality

Decides rule forms, thresholds and the publish gate, on Postgres and MySQL. Neighbours: rule tests `pipeline-testing`, quarantine `pipeline-design-patterns`, DLQs `streaming`, parity `pipeline-change`, personal data `data-governance`, contract gates `de-design-principles`.

## Refuse
- `INSERT IGNORE`, `REPLACE INTO` or `ON CONFLICT DO NOTHING` in a publish: a duplicate with a new status was dropped without a word. Lifts when the key is an immutable event id and a duplicate is a replay.
- A key declared on an engine that does not enforce it, with no query proving it. Lifts when the check query runs after every load.
- A reconciliation of a table against its own staging. Lifts never: the baseline is the extract's own count.
- A volume threshold with no backtest. Lifts while history holds under four clean same-weekday points; the rule then monitors and never blocks.
- A publish verdict while the publish statement breaks rule 5 or 6. Fix it in the same change and rerun the rules on what it writes; lifts when another team owns the publish: the verdict is no, with the fix attached.

## Rules
1. A rule is a query returning violating rows with `rule_id` and key; zero rows passes. What it protects and whether it blocks go in its registry row, never in the SQL file. Check: the real batch minus its defects (corrections kept) returns nothing and one bad row returns its key, on both engines.
2. Scope a rule by load id or the batch's key set, never by a range on a nullable column: a row with NULL `ordered_at` escaped `required_not_null` scoped by time, and a time-scoped publish dropped it while staging and target counted 4 and 4. Check: no rule filters on a nullable column's range.
3. After each join, assert the driving table's rows and summed measure are unchanged: a second current segment row turned 4 rows and 54,499 into 6 and 57,498. Check: `join_preserves` empty.
4. Staging is unconstrained; the published table carries PK, NOT NULL, CHECK and FK where the engine enforces them. A Postgres partitioned table's key must include the partition column; a partitioned InnoDB table refuses foreign keys; MySQL ignores an inline column `references`. Each unenforced key is a query. Check: DDL plus `customer_orphan` and `grain_across_batches`.
5. Publish in one transaction: delete, insert, blocking rules, commit. Under autocommit a failed insert after the delete left the day empty (0 of 4 rows); in one transaction the rollback kept 4. A check spanning statements outside it runs on one repeatable-read snapshot: under read committed a concurrent insert moved the sum between the count and the sum (54,499 to 54,799). A late-data rerun reruns the checks. Check: a test that fails the insert.
6. Delete the business date and every key being inserted, in one statement. Deleting the date alone leaves an order whose date was corrected in both days. A key whose new row is rejected is left alone, so its last published row survives. Cross-batch grain runs on the target after the insert, inside the transaction; against staging it flags every legitimate correction. Check: `grain_across_batches` empty after the insert.
7. Reconcile to an independent baseline: the extract manifest per load and currency, `in = published + rejected`, driven from the currencies on both sides so a published currency the manifest lacks is a row. Check: `reconcile_manifest` empty.
8. Quarantine or fail by what the consumer reads: an additive money mart fails closed or publishes a completeness row; state the rejected share on the measure: one rejected row was 20% of rows and 99.4% of amount. Check: `completeness` stored per load.
9. Thresholds come from `scripts/backtest_threshold.py`: same-weekday median over four clean past weeks, incident and calendar exception days excluded, a 20% drop planted on every clean day must fire, a rule firing on most days is noisy. On the 70-day asset a global mean and 2 sigma missed 33 of 39 planted drops; a trailing 7-day mean fired on every one of 39 clean days; the weekday median at 0.9 fired once, on the real Tuesday drop, and caught 2 of 2 incidents. Check: backtest output in the change.
10. Null rate on a nullable column is a rule (`null_rate`), stored per load and thresholded by rule 9: a constraint cannot see drift.
11. Determinism: rerun the interval and compare `count(*)` with an order-free sum of 64-bit row hashes, row text built with explicit casts and fixed formats, NULL apart from empty. `row_number()` over a tie with no tiebreak changed the hash when the same 12 events loaded in two physical orders; with the id as tiebreak it held. XOR cancels any pair: `a b b` and `a c c` match on count and XOR, and the sum tells them apart. Check: `state_hash_postgres` or `state_hash_mysql` equal across two runs.
12. MySQL string rules name the collation: `'PAID' = 'paid'` under `utf8mb4_0900_ai_ci`; `'paid '` equals `'paid'` under PAD SPACE `utf8mb4_bin`, not under `utf8mb4_0900_bin`. Without strict `sql_mode` an `INSERT ... SELECT` or a multi-row insert stores 0 for a NULL into a NOT NULL integer; a single-row insert raises. Check: code columns use `utf8mb4_0900_bin`; the session mode holds `STRICT_TRANS_TABLES`.

## Forks to measure
- Threshold method. Metric: false alarms over history with zero planted drops missed; ties go to weekday median, then the bound closest to 1 that stays quiet.
- Quarantine against fail. Metric: rejected share on the summed measure against the contract's limit.

## Checklist
- [ ] Each rule's registry row names what it protects and whether it blocks.
- [ ] Each rule proven on a clean and a one-bad-row fixture on Postgres and MySQL.
- [ ] The publish statement that will run is the one gated: one transaction, its delete covering the date and the inserted keys.
- [ ] `reconcile_manifest` against the extract's own counts.
- [ ] Rejected share stated on the measure.
- [ ] Volume and null-rate thresholds with backtest output.
- [ ] Rerun hash equal on a tie fixture loaded in two orders.
- [ ] MySQL collation and strict mode named.
- [ ] No line of code you wrote starts with `#` or `--` and no function has a docstring: search every file you wrote.

## References
- [references/worked-example.md](references/worked-example.md): the rule catalog and backtest, with output.
- [references/failure-modes.md](references/failure-modes.md), with repros.
- Rules: `assets/rules/*.sql`, one text for Postgres and MySQL except the hashes. Registry: `assets/templates/quality-contract.md`. Run `python "${CLAUDE_SKILL_DIR}/scripts/backtest_threshold.py" history.csv --exceptions dates.txt --today D --value N`.
