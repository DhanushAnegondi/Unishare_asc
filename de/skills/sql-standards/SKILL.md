---
name: sql-standards
description: "SQL that returns the same rows on every run: joins, dedup, intervals, upserts on Postgres and MySQL. Use when writing or reviewing SQL."
---
# SQL standards

Decides what a query returns on Postgres and MySQL under joins, NULLs, clocks, ties and concurrent writers. Types, DDL and batch size: `db-development`; money: `data-modeling`.

## Refuse
- An in-process engine as the test database: it computes `||`, division and collations differently from the target. Lifts when it is the production engine.
- One SQL file for both dialects: it gives up `on conflict ... where`, `returning`, row aliases. Lifts when both engines ship.
- `distinct` added until a join's totals look right. Lifts when the distinct set is the output grain.
- Comment lines or docstrings in delivered SQL or scripts, or a comment in place of a test: the why goes in the reply, a known limit in a test name. Lifts when the files beside it carry comments.

## Rules
1. A join to what should be one row keeps the driving table's `count(*)` and `sum(measure)`. A history table joined without its validity range repeats a customer's orders per version and an inner join drops a customer with none: 4 orders and 420 became 5 and 650. Fix: as-of predicate, or aggregate the many side first. A right-table filter of a left join goes in `on`: in `where` 3 customers became 1. Flip: a join meant to multiply names the new grain.
2. A ratio is computed at its grain: order value is revenue over `count(distinct order_id)`, not `avg` over items (200.33 against 300.50). Postgres `int / int` truncates (300), MySQL keeps 4 digits (300.5000): cast to numeric, divide last, round once. A zero divisor raises on Postgres and is NULL on MySQL: `nullif(divisor, 0)` gives both NULL.
3. A daily number is cut in the business zone, by column type. Postgres `timestamptz`: `cast(ts at time zone 'Asia/Kolkata' as date)`; `timestamp` holding UTC: `cast(ts at time zone 'UTC' at time zone 'Asia/Kolkata' as date)` (the one-step form counted 19:30 UTC on the 5th). MySQL `datetime` holding UTC: `date(convert_tz(ts, '+00:00', '+05:30'))`; a `timestamp` column is read in the session zone first, so set `time_zone = '+00:00'` (under +05:30, 14:00 UTC counted on the 6th).
4. Intervals are `ts >= :start and ts < :end`, bound; no `now()`, `current_date` or `curdate()` in a model, or a rerun reads another interval. Convert the bounds to the column's type, never the column to the bounds': 8,640 of 200,000 rows by Index Only Scan against Seq Scan. Every scanned table is bounded or joined to the bounded set before it aggregates. MySQL `datetime(6)` rounds `23:59:59.9999996` into the next day.
5. Every `row_number`, `limit` and window order ends in a unique column: two tied rows loaded in opposite orders kept `x` in one table, `y` in the other. `sum() over (order by ts)` gives tied rows one total (30, 30); add `id` and a `rows` frame.
6. Keys and hashes encode columns typed, delimited, NULL apart from empty: Postgres `md5(row(a, b, c)::text)`, MySQL `md5(json_array(a, b, c))`. `concat` skips NULL on Postgres (3 rows, 1 key) and returns NULL on MySQL. Timestamps and numbers enter through `to_char` with a fixed format: row text follows the session zone.
7. MySQL compares text with a number as double, so `'9007199254740992'` matched id 9007199254740993 and `'123abc' = 123` holds; Postgres refuses: cast the text side to the integer type. Collations decide equality: `utf8mb4_unicode_ci`, `_general_ci` and `utf8mb4_bin` count `'paid '` as `'paid'`; the default `0900_ai_ci` folds case. Check: collation per compared column in `information_schema.columns`.
8. Upserts dedupe the source on the key: Postgres raises `21000`, MySQL applied both and kept the older status. Write only a newer version (`where excluded.v > t.v`; MySQL `if(newer, new, old)` per column, version assigned last). A wide window passes a guard-less upsert: the fixture window holds the older row alone.
9. `default now()` is not commit order: it is transaction start (Postgres) or statement start (MySQL), so a row committed after the run read past it is lost (2 committed, 1 read). Cap the run end at the oldest open transaction (`pg_stat_activity.xact_start`; `innodb_trx.trx_started`, whole seconds, minus 1 s), or re-read a lookback no shorter than the longest loader transaction, re-scanning lookback over interval. Flip: a commit-ordered LSN needs neither.
10. Statements that must agree share a snapshot: Postgres `repeatable read`, MySQL `start transaction with consistent snapshot`; under read committed a loader landed between the facts and the control total. Flip: a single-statement job needs none.
11. One commit per idempotent unit; a lock timeout rolls the unit back. MySQL 1205 undoes only the waiting statement, so a commit kept the first write; Postgres `55P03` aborts it all.
12. One runner per job key: the advisory lock belongs to its connection, so lock and writes share it. Postgres `pg_try_advisory_lock(namespace, key)`, MySQL `get_lock(name, 0)`; a busy key exits as skipped.

## Forks to measure
Protocol: `pipeline-change`.
- Interval write: delete and insert in one transaction, guarded upsert, partition swap. Metric after a zero parity diff: lock waits, runtime, WAL (`pg_current_wal_lsn()` delta) or binlog bytes. Tie: delete and insert.
- Cursor: capped end or lookback. Metric: rows read per run. Tie: the cap.

## Checklist
- [ ] Test asserts driving `count(*)` and `sum` equal the output's after each join, and fails with the as-of predicate deleted (output shown)
- [ ] A fixture row in the business zone's evening, on the column's real type, lands on the next day; `explain` shows an index or partition condition on each interval bound's raw column
- [ ] The model has no `now()`, `current_date`, `curdate()` or `clock_timestamp()`
- [ ] Every `row_number`, `limit` and window order ends in a unique column; no `concat` in a key or hash
- [ ] Upsert fixture: newer row in the target, older alone in the window, newer kept
- [ ] Cursor end capped, or lookback and re-scan factor written down
- [ ] Multi-statement jobs name their snapshot; the lock-timeout path rolls back; two concurrent runs, the second prints skipped
- [ ] `run.py` on both engines matches the reference rows the change relies on
- [ ] `rg -n '^\s*(--|#|/\*)|"""' <files this change created or edited>` prints nothing

## References
[Worked example](references/worked-example.md): a change feed applied hourly on both engines. [Failure modes](references/failure-modes.md). [Postgres and MySQL](references/postgres-mysql.md): each dialect row, both engines.

```
python ${CLAUDE_SKILL_DIR}/scripts/repro/run.py --dsn-env DE_PG_DSN [--case upsert_guard]
```
