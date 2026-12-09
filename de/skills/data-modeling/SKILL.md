---
name: data-modeling
description: Fix grain, keys, history and what a mart promises its readers. Use for facts, dimensions, SCDs, restatement and metrics.
---
# Data modeling

Decides grain, keys, history shape, money and the promise a curated table makes to its readers. Rule forms, thresholds and reconciliation: `data-quality`. OLTP keys and DDL: `db-development`. Key text encoding: `sql-standards`.

## Refuse
- A dimension for an attribute no consumer query filters or groups by. Lifts when the query log shows one.
- A fact key resolved on the current-row flag of a history dimension. Lifts for a type 1 dimension, one row per key.
- A metric defined in two models. Lifts when one is a view selecting the other.
- A grain change by `alter table`. Lifts never: it is a new table beside the old one (rule 16).

## Rules
1. Prove the source grain before model SQL: `source_grain` on the declared key. A duplicated snapshot row doubles versions, a duplicated line doubles revenue, and every later grain check reads the model, not the source. Then declare each model table's grain as a key and enforce it in the build: primary key, or `fact_grain` on that key, entry facts included. Check: `source_grain` output in the change; `fact_grain` empty.
2. A closed period a reader acted on takes reversal and rebook rows: per edit, the old amount negated and the new one booked, each with `recorded_at`. Overwrite to latest state moves the closed month on the next rebuild: October INR fell from 197,423.03 to 197,071.32 after edits to 6 of 155 lines. Measure the share of lines edited after close from the edit log; overwrite wins only when it is zero over past closes or nobody reads a closed period. Entries rebuilt from an edit log reproduce a close only while the log is append-only and kept; otherwise store each close's figure insert-only at the close, never rebuilt, and compare the entries to it. Check: `closed_period_drift` is empty.
3. Write `contract.md` beside the model from `assets/templates/model-contract.md` before the reply: closed-period rule, as-reported (entries recorded by the close, or a snapshot per close) and as-of queries, restatement window, who is told. A value only the consumer can set is an open question in the file. Check: the file is in the change; its two queries return the close figure and the current one.
4. Resolve history keys at load on the event time over half-open `[valid_from, valid_to)` with a sentinel open end, never the current-row flag: late facts then take today's attribute (66 of 301 in the drill). The fact keeps the durable id beside the version key, so as-was and as-is are each one join. Check: `stale_key` is empty; a fixture fact dated before the latest version gets the older key.
5. Write the first-version rule: the first version starts at a sentinel, or, when earlier values are known to differ, those facts go to the member's inferred row. Left at the first snapshot, older facts fall to Unknown while key, grain and total checks pass: 85 of 301 facts. Check: `unknown_share` per load date, alerted on change.
6. An inferred member's key is the key its first real version will get: business key hashed with the sentinel start. With rule 5 the arriving version takes that key and stored fact keys survive the rebuild; keyed on the first snapshot, 4 facts pointed at nothing. Check: `orphan_key` after the rebuild that adds the member.
7. A backdated dimension correction re-resolves the stored keys of the corrected members over the corrected range in the same run: a 1% correction left 1,019 of 2M keys stale. Flip: no stored key, range join at query time (fork below). Check: `stale_key` after every dimension load.
8. Settled money is integer minor units with the currency's exponent from one table (JPY 0, USD 2, INR 2); derived amounts (FX, tax, allocation parts) are decimal at higher scale, rounded once where they settle. Never float: ten 0.1 doubles sum to 0.9999999999999999 on Postgres and MySQL. Never sum across currencies: group by currency, or read a converted column carrying its rate and rate date. Check: `float_money` is empty; each money measure in the contract names its currency column.
9. Allocate with a remainder rule so parts sum to the whole: floor each share, the largest share takes the remainder, line number breaks ties. Integer division truncates toward zero in Postgres `/`, MySQL `div` and DuckDB `//` (-7 by 2 is -3) and floors in Python (-4): a negative line gets a ceiling and SQL and Python disagree. Allocate on non-negative bases; book negative lines apart. Check: per order, parts sum to the header.
10. Derive the business date at load from the UTC instant in the business zone, named per fact: 2026-10-31 19:30 UTC is 1 November in Asia/Kolkata; a UTC cut moved 7 lines across a month. Flip: a consumer reporting in UTC. Check: a fixture order near midnight lands on the zone's day.
11. Tables rebuilt from source key on a deterministic hash of the business key (and version start), 16 bytes: a sequence key renumbers on a full rebuild and every stored fact key and downstream extract points at another row. Flip: an append-only table never rebuilt takes an identity key. Width: extra bytes × keys × rows; 16 against 8 bytes, five keys, 1e9 rows is 40 GB before indexes. Check: DDL; two builds give equal keys.
12. Ratios ship as numerator and denominator; `avg` of a stored ratio weights every row alike. A balance sums across accounts, never across days. The contract labels each measure additive, semi-additive or non-additive. Check: no `avg` over a stored ratio; a month balance equals its last day.
13. An attribute changing faster than the range join affords leaves the dimension for a band mini-dimension or a fact column. Measure `versions_per_key` p99 on source history and run `fork_bench.py key --versions <p99>`; move the attribute out when the range-join arm loses outside the tie band. Check: the top of `versions_per_key` after the first month.
14. A rebuilt table holds no wall-clock value: stamp rows with source event, edit or close times. `now()` in a build makes two builds differ, so a rerun cannot show it reproduced a figure. Flip: a load-audit column in a table no consumer reads. Check: two builds, equal tables.
15. Personal attributes stay out of conformed dimensions every mart joins: `data-governance`.
16. A changed live mart is built as v2 beside v1 and diffed before cutover: `pipeline-change`.

## Forks to measure
- Precomputed key against query-time range join. Metric: engine CPU of the consumer's top query, plus precompute and re-resolution after a correction. At 2M facts, 400k versions: 50 against 74 ms, 716 ms to precompute, 76 ms to re-resolve 1%. Tie, meaning the three-run ranges overlap: range join (no stored key to go stale).
- Periodic snapshot against range table. Metric: rows and month-end query CPU. At 20k accounts, 365 days, 2% daily change: 7.3M against 166k rows, 57 against 73 ms. Tie: range table.
- Reversal against overwrite: the share of lines edited after close decides, not a timing (rule 2).

## Checklist
- [ ] `source_grain` output attached before model SQL; `fact_grain` empty on every model table.
- [ ] `contract.md` committed; its as-reported and as-of queries run and return the close and current figures.
- [ ] `closed_period_drift`, `stale_key`, `orphan_key`, `history_ranges` empty after each load.
- [ ] `unknown_share` stored per load date.
- [ ] First-version rule and inferred key form in the contract.
- [ ] `float_money` empty; each money measure in the contract names its currency column.
- [ ] Business zone named per fact; a near-midnight fixture order on the zone's day.
- [ ] Two builds give equal tables; no `now()` in a build.
- [ ] Fork records: arms, metric, three runs, winner.
- [ ] No line of code you wrote starts with `#` or `--` and no function has a docstring: search every file you wrote; the why goes in the contract or the reply.

## References
- [references/worked-example.md](references/worked-example.md): three drills and two forks, with output.
- [references/failure-modes.md](references/failure-modes.md), with repros.
- [references/checks.md](references/checks.md): every named check, one text for Postgres and MySQL.
- Contract: `assets/templates/model-contract.md`. Run `python "${CLAUDE_SKILL_DIR}/scripts/history_drill.py"`, `close_drill.py`, `fork_bench.py key|snapshot`.
