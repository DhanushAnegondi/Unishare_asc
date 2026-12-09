# Postgres and MySQL

Every row below is a probe in `scripts/repro/cases.py`; `run.py` prints what the engine under the DSN returns, and
`tests/de/test_sql_standards.py` fails when an engine stops returning it. Re-run it before relying on a row for an
engine version this table was not run on.

```
python scripts/repro/run.py --dsn-env DE_PG_DSN
python scripts/repro/run.py --dsn-env DE_MYSQL_DSN --case dialect:concat_null
```

## Expressions

| Probe | Query | Postgres | MySQL |
|---|---|---|---|
| `concat_null` | `concat('a', null, 'b')` | `ab` | NULL |
| `concat_ws_null` | `concat_ws('\|', 'a', null, 'b')` | `a\|b` | `a\|b` |
| `pipes` | `'a' \|\| 'b'` | `ab` | `0` (logical or) |
| `cast_char` | `cast(12345 as char)` | `1` | `12345` |
| `int_division` | `7 / 2` | `3` | `3.5000` |
| `division_by_zero` | `1 / 0` | error `22012` | NULL |
| `division_nullif` | `1 / nullif(0, 0)` | NULL | NULL |
| `divide_then_multiply` | `1.0 / 3 * 3` | `0.99999999999999999999` | `1.00000` |
| `null_safe_equal` | Postgres `null is not distinct from null`, MySQL `null <=> null` | true | `1` |
| `is_distinct_from` | `1 is distinct from 1` | false | error 1064 |
| `row_as_text` | Postgres `row('a', null, '')::text`, MySQL `json_array('a', null, '')` | `(a,,"")` | `["a", null, ""]` |
| `string_number` | `'123abc' = 123` | error `22P02` | `1` |
| `big_id_text_number` | text `'9007199254740993'` = `9007199254740992` | error `42883` | `1` |
| `business_day` | 2026-10-05 19:30 UTC as a +05:30 date | `2026-10-06` | `2026-10-06` |
| `except_all` | `(1 union all 1) except all (1)`, counted | `1` | `1` |
| `datetime_fraction_rounds` | `cast('2026-10-31 23:59:59.9999996' as datetime(6))` | | `2026-11-01 00:00:00` |
| `now_text_length` | `length(cast(now() as char))` | | `19`: no fraction; `now(6)` keeps microseconds |

Business-day forms by column type, each with its failing one-step form (cases `business_day`, `business_day_timestamp`, `business_day_session`):

| Column | Form | Fixture | Naive form returns |
|---|---|---|---|
| Postgres `timestamptz` | `cast(ts at time zone 'Asia/Kolkata' as date)` | 19:30 UTC | `2026-10-05` for a UTC cut |
| Postgres `timestamp` holding UTC | `cast(ts at time zone 'UTC' at time zone 'Asia/Kolkata' as date)` | 19:30 | `2026-10-05` for `ts at time zone 'Asia/Kolkata'` |
| MySQL `datetime` holding UTC | `date(convert_tz(ts, '+00:00', '+05:30'))` | 19:30 | `2026-10-05` for `date(ts)` |
| MySQL `timestamp` | the same form under `set time_zone = '+00:00'` | 14:00 UTC | `2026-10-06` under a `+05:30` session |

## Comparison and collation (MySQL)

| Probe | Query | MySQL |
|---|---|---|
| `case_compare` | `'ABC' = 'abc' collate utf8mb4_0900_ai_ci` | `1` |
| `trailing_space_0900` | `'paid ' = 'paid' collate utf8mb4_0900_ai_ci` | `0` |
| `trailing_space_legacy` | `'paid ' = 'paid' collate utf8mb4_general_ci` | `1` |
| `trailing_space_bin` | `'paid ' = 'paid' collate utf8mb4_bin` | `1` |

Postgres returned false for both `'ABC' = 'abc'` and `'paid '::text = 'paid'`.

## Writes and sessions

| Topic | Postgres | MySQL | Case |
|---|---|---|---|
| Upsert | `insert ... on conflict (k) do update set c = excluded.c where excluded.v > t.v` | `insert ... values (...) as new on duplicate key update c = if(new.v > t.v, new.c, t.c), v = if(...)`, `v` last | `upsert_guard`, `guard_column_order` |
| Duplicate key in one upsert source | error `21000` | applied in scan order | `duplicate_source` |
| Unchanged update row count | 1 | 0; 1 with `CLIENT_FOUND_ROWS` | `affected_rows` |
| Lock timeout | `set local lock_timeout`; `55P03` aborts the transaction | `innodb_lock_wait_timeout` (seconds); 1205 undoes the statement only | `lock_timeout` |
| One snapshot for several statements | `begin isolation level repeatable read` | `start transaction with consistent snapshot` | `snapshot` |
| Read committed under statement binlog | | error 1665 on write | `dialect:read_committed_statement_binlog` |
| `default now()` | transaction start | statement start (`now(6)` for microseconds) | `now_cursor` |
| Oldest open transaction | `min(xact_start)` from `pg_stat_activity` | `min(trx_started)` from `information_schema.innodb_trx`, a `datetime` with no fraction | `now_cursor`, `dialect:trx_started_type` |
| Advisory lock | `pg_try_advisory_lock(ns, key)`; another connection's unlock returns false | `get_lock(name, 0)`; another connection's `release_lock` returns 0 | `advisory_lock` |

## Plans

| Topic | Postgres | MySQL | Case |
|---|---|---|---|
| Executed plan of a write | `explain (analyze)` runs it; `rollback` leaves sequence values used | `explain analyze update` returns `<not executable by iterator executor>` and changes nothing | `analyze_rollback`, `dialect:explain_analyze_update_runs` |
| Plan for bound parameters | `explain (generic_plan) ... $1` | none | `dialect:generic_plan` |
