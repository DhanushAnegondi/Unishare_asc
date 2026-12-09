# Worked example: the orders fact suite

`assets/orders_fact/` is one daily load and the suite written for it before anything else was trusted.
`load_orders.py` replaces one day of `fct_orders` from `stg_order_events`. `conftest.py` is one `db` fixture over
SQLite, Postgres 17.12 and MySQL 8.4.13 with production's session settings copied in. `test_load_orders.py` holds the
tests, `diff.sql` the multiset diff. The mutants come from `scripts/sql_mutants.py` and run through `scripts/mutate.py`.

## Contract, written before the tests

| Part | Contract |
|---|---|
| Write form | replace the day: delete `order_date = day`, insert the day, one transaction |
| Interval | `event_ts` from midnight inclusive to the next midnight exclusive, UTC |
| Version | latest by `updated_at`, then `ingest_seq`; a latest `op = 'D'` removes the order |
| Joins | inner join `accounts` on tenant and account; segment in force at `event_ts`, half-open validity; none gives `unknown` |
| Grain | one row per `(order_date, order_id)`, the primary key |
| Load-time column | `loaded_at`, never compared except on the partition a backfill must not touch |

The day-one fixture has 13 events and 7 expected rows, written by hand: rows at midnight, at 23:59:59.999999 and at the
next midnight; an event at a segment's `valid_from`; one account id in two tenants; an orphan account; an account with no
segment and 3,000,000,000 cents; two versions 1 microsecond apart whose later one has the lower `ingest_seq`; a tie on
`updated_at`; an insert followed by a delete.

## Ran

Fast tier, system interpreter (Python 3.11.3, SQLite 3.40.1, pytest 8.2.0), in `assets/orders_fact/`:

```
python -m pytest -q -k sqlite
11 failed, 5 passed, 1 skipped, 34 deselected in 0.93s
E   sqlite3.IntegrityError: UNIQUE constraint failed: fct_orders.order_date, fct_orders.order_id
```

The first draft of the loader joined segments on `account_id` alone. Running its select by hand showed `O1` twice, as
`retail` and as `wholesale`: tenant `T2` also has an `A1`. The join gained `s.tenant_id = r.tenant_id`, then:

```
python -m pytest -q -k sqlite
16 passed, 1 skipped, 34 deselected in 0.96s
```

The skip is `test_the_session_matches_production[sqlite]`, reported as "not run". Container tier, shared virtual
environment (Python 3.11.16, psycopg 3.3.9, PyMySQL 1.2.4), `DE_PG_DSN` and `DE_MYSQL_DSN` set, tables created once per
session:

```
python -m pytest -q -k "postgres or mysql" --durations=3
34 passed, 17 deselected in 36.10s
5.85s call  test_load_orders.py::test_two_runs_of_one_day_at_once_leave_the_rows_of_one_run[mysql]
```

The same command ran again while other processes used the engines and took 116.21s for the same 34 passed, so a wall
time on this machine is a range, not a number. The SQLite tier and the container tier are 16 + 1 and 34 of the 51 tests.

## Mutation run

`python scripts/mutate.py --root assets/orders_fact --target load_orders.py --ops all --edits <file> -- python -m pytest -q -k <engine>`
for each engine. 19 operator mutants plus 4 write-path edits: `append_without_replace`, `delete_committed_separately`,
`delete_without_day_filter`, `tombstone_before_ranking`.

| Tier | Baseline | Killed | Survived |
|---|---|---|---|
| SQLite 3.40.1 | green | 23 of 23 | 0 |
| Postgres 17.12 | 17 passed in 12.12s | 23 of 23 in 257s | 0 |
| MySQL 8.4.13 | 17 passed in 52.62s | 23 of 23 in about 23 minutes | 0 |

Fixture mutants, `--target conftest.py`, each run on the engine it targets and killed by the test named for it:

| Mutant | Killed by | Where |
|---|---|---|
| `no_primary_key` | `test_two_runs_of_one_day_at_once_leave_the_rows_of_one_run[postgres]` | MySQL and SQLite concurrent runs still end as one run |
| `mysql_datetime_without_fraction` | `test_versions_one_microsecond_apart_keep_the_later_one[mysql]` | rounding moves 23:59:59.999999 to the next day |
| `amount_as_int` | `test_an_account_without_a_segment_lands_in_the_unknown_bucket_with_a_wide_amount[postgres]` | SQLite stores 3,000,000,000 in an `integer` column |
| `postgres_session_not_copied`, `mysql_session_not_copied` | `test_the_session_matches_production[<engine>]` | server defaults differ from production's |

What the run showed:
- `drop_tiebreak` failed `test_a_tie_on_updated_at_resolves_by_ingest_seq_in_either_load_order[postgres-forward]` and
  `[mysql-forward]` and not the `reversed` arm. A suite with only the reversed load would have let it live.
- Two runs at once on MySQL: the second run's `delete from fct_orders where order_date = '2026-11-02'` sat in
  `LOCK WAIT` in `information_schema.innodb_trx` until the first committed, then committed itself; the table held 7 rows.
  On Postgres the second delete does not wait for rows it cannot see, so only the key stops a doubled day.
- A MySQL `datetime` column without `(6)` stored `'2026-11-02 23:59:59.7'` as `2026-11-03 00:00:00`; a `datetime(6)`
  column kept `23:59:59.7`.
- 3,000,000,000 in an `int` column: SQLite stored it as an integer; Postgres raised `out of range`; MySQL under
  `STRICT_TRANS_TABLES` raised `Out of range`, and with `sql_mode = ''` stored 2,147,483,647 and logged warning 1264.
- A text timestamp compares as text: `'2026-11-02 00:00:00.000000' > '2026-11-02 00:00:00'` is true, so
  `'2026-11-03 00:00:00.000000' between '2026-11-02 00:00:00' and '2026-11-03 00:00:00'` is false while the same
  value without a fraction is true. The eval's seed carries fractional and whole-second text for the same reason.

The eval `tests-before-refactor` ran the same way against its own loader. The reference suite passed on the correct
loader (7 passed) and killed all six mutants. On the shipped loader it failed 5 tests and passed 2: the
append without replace, the closed upper bound and the missing tie-break are defects for the owner. The naive suite
passed on the shipped loader (3 passed) and killed nothing.

## Fork: container fixture scope

`ORDERS_FACT_DB=g6b`, `-k "postgres or mysql"`, 34 tests, same session:

| Fixture | Result |
|---|---|
| tables created once per session, emptied per test | 34 passed in 36.10s; 34 passed in 116.21s on a busy machine |
| tables created per test (`ORDERS_FACT_TABLES=per_test`) | 29 of 34 done when stopped at 560s; two earlier runs stopped at 120s with 10 and 13 done |

Every session run finished inside the time a per-test run reached part of the suite, so session tables win by more than
the noise. The per-test arm never finished, so whether it hides an order-dependent failure is not measured.

## Decisions

| Decision | Chosen | Rejected | Measured reason |
|---|---|---|---|
| Expected rows | literals from the contract | rows from a second load | the naive suite compared two loads and passed on the broken loader |
| Comparison | `Counter` of named columns | `set`, plain `except` | plain `except` returned nothing for a doubled row on SQLite, Postgres and MySQL; `diff.sql` returned `surplus` 1 for the doubled row and -1 for the row only in the rebuild |
| Fault injection | proxy connection that forwards every other attribute, in the test | flag on `load_day`; proxy with a hand-listed method set | the proxies killed `append_without_replace` and `delete_committed_separately` with `load_day(conn, day, paramstyle)` unchanged; the suite stayed green on the loader rewritten to `conn.execute` and to `cursor.executemany`, which a hand-listed proxy broke |
| Container fixture | tables created once per session, emptied per test | tables created per test | fork above: 36.10s against 29 of 34 tests in 560s |
| Tiers | SQLite fast tier plus Postgres and MySQL | Postgres and MySQL only | SQLite killed all 23 loader mutants; the engine-only defects came from the fixture mutants |

## Did not run

- History-table invariants: no SCD table in this asset; the rule stands on the tombstone and rerun fixtures only.
- Rule 13: no performance fixture; no plan or runtime baseline was taken.
- Spark partition overwrite: Spark here cannot start on Windows without `winutils`; the row was removed from the failure table.
