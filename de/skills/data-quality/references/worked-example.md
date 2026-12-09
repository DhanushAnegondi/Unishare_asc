# Worked example: gate one day of orders

One day of orders (business date 2026-11-24, load 2) goes from `stg_orders` to `orders`. Every figure below is an assertion in `tests/de/test_data_quality.py` that passed on Postgres 17 and MySQL 8.4, or output of `scripts/backtest_threshold.py` on the shipped history.

## Tables

| Table | Role | Constraints |
|---|---|---|
| `stg_orders` | Landed batch, keyed by `(load_id, row_no)` | none: bad rows must land so rules can name them |
| `orders` | Published | PK `(order_id, business_date)`, NOT NULL on every required column |
| `customers`, `customer_segment` | Dimensions the batch joins | `customers` PK |
| `extract_manifest` | The extract's own count and amount per currency | written by the extractor, never by the load |
| `rejects` | `(load_id, row_no, rule_id)` per quarantined row | none |

The clean batch: 4 rows, 54,499 minor units, one NULL `country`. Order 9 was published on 2026-11-23 by load 1 and arrives again with its date corrected to 2026-11-24. MySQL code columns use `utf8mb4_0900_bin`.

## Rules, clean and one bad row

Every file takes `%(load_id)s` (the hashes and `publish.sql` also take `%(business_date)s`); both engines' Python drivers bind the same text.

| File | Blocks or monitors | Clean batch | One bad row added | Returned |
|---|---|---|---|---|
| `required_not_null.sql` | blocks | no rows | row 5 with each required column NULL in turn | row 5, for all six columns |
| `grain_in_batch.sql` | blocks | no rows | a second order 2 | order 2 |
| `accepted_status.sql` | blocks | no rows | status `lost`, then `PAID` | row 5 both times |
| `customer_orphan.sql` | blocks | no rows | customer 99 | row 5 |
| `amount_range.sql` | blocks | no rows | amount -1 | row 5 |
| `join_preserves.sql` | blocks | no rows | a second current segment row for customer 11 | 4 rows, 6 joined; 54,499, 57,498 joined |
| `grain_across_batches.sql` | blocks, after insert, inside the publish transaction | no rows | publish deleting by date only | order 9, 2 copies |
| `reconcile_manifest.sql` | blocks | no rows | NULL-time row, time-scoped publish | INR: manifest 3, accounted 2 |
| `completeness.sql` | monitors; blocks above the contract's share | 4, 0, 54,499, 0 | customer 99 with 9,000,000, quarantined | 5 rows, 1 rejected; 9,054,499, 9,000,000 rejected |
| `null_rate.sql` | monitors, backtested | 4 rows, 1 NULL country | none | none |
| `state_hash_postgres.sql`, `state_hash_mysql.sql` | blocks on rerun | count and hash | one amount changed by 1 | same count, new hash |

`publish.sql` deletes the business date and every key being inserted, then inserts the rows not in `rejects` under the load's business date; a rejected correction keeps its last published row.

## Three mechanisms the catalog guards against

1. NULL key escape. Rewrite the scope of `required_not_null.sql` to `ordered_at >= '2026-11-24' and ordered_at < '2026-11-25'` and add a row with NULL `ordered_at`: no rows. With `load_id`: row 5. Publish with the same time scope: staging and target count 4 and 4, so a reconciliation of the table to its staging balances; `reconcile_manifest.sql` returns INR with manifest 3 and 2 accounted.
2. Half-published day. Publish, add a row with NULL `ordered_at`, publish again under autocommit: the delete commits, the insert fails on NOT NULL, the day holds 0 rows. The same publish on a connection with autocommit off, rolled back after the error: 4 rows.
3. Split snapshot. A reader counts the day (4), another session inserts order 6 for 300, the reader sums: 54,799 under read committed, 54,499 under repeatable read.

## Determinism

Twelve events, two per order, tied on `updated_at`, loaded in ascending and then descending `event_id` order. `row_number() over (partition by order_id order by updated_at desc)` picks a different status for some orders and the hash differs. Adding `event_id desc` to the window makes both hashes equal. The Postgres hash is `sum(('x' || left(md5(row_text), 16))::bit(64)::bigint)` over `row(...)::text` with `to_char(ordered_at, 'YYYY-MM-DD"T"HH24:MI:SS.US')`; MySQL sums `conv(left(sha2(json_array(...), 256), 15), 16, 10)` with `cast(ordered_at as char)`. Neither hash is comparable across engines. Rows `{a, b, b}` and `{a, c, c}` have the same count and `bit_xor` and different sums.

## Volume threshold

`assets/volume-history.csv`: 70 days from 2026-09-15, weekdays near 1,000, Saturdays 600, Sundays 400, noise within 4%; a holiday on 2026-10-02 at 35% listed in `assets/volume-exceptions.txt`; incidents on 2026-10-14 and 2026-11-05 at 12% flagged `incident=1`; an unflagged 20% drop on Tuesday 2026-11-10.

```
python scripts/backtest_threshold.py assets/volume-history.csv --exceptions assets/volume-exceptions.txt --today 2026-11-24 --value 800
method          param  days false_alarms incidents missed_drops  alarm days
global_sigma      2.0    41            1    2/2              33  2026-11-01
trailing_mean    0.95    41           39    2/2              12  2026-10-15 2026-10-16 ... 2026-11-23
weekday_median    0.9    40            1    2/2               0  2026-11-10
pick: weekday_median 0.9, 1 false alarms, 0 of 38 planted 20% drops missed
2026-11-24 value 800: FIRES
```

Exit 1 (0 quiet, 2 no pick, 3 any error). The same pick on `--today 2026-11-22 --value 402` (a Sunday) prints `quiet` and exits 0. The one alarm of the pick is the real Tuesday drop nobody flagged; the global rule never saw it. With fewer than 28 days of history, or fewer than four clean same-weekday points, the script gives no verdict and the rule stays monitoring.

## Ran / did not run

- Ran: every rule file on Postgres 17.12 and MySQL 8.4.13; the backtest on the shipped history and on synthetic series in the tests; the Postgres partitioned-key error; the MySQL partitioned foreign-key error, collations and non-strict mode.
- Did not run: check cost at volume.
