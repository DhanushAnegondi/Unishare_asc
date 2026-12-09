# Worked example: an hourly change feed into a current-state table

`order_changes` receives one row per change, at least once, with `source_lsn` in commit order and `loaded_at`
stamped by `default now()`. An hourly job keeps `orders_current` at one row per order, on Postgres and on MySQL. A
straggler for order 1 (`placed`, LSN 99) arrives a day after its newer change (`paid`, LSN 101).

## Commands

```
python scripts/repro/run.py --dsn-env DE_PG_DSN --case duplicate_source --case upsert_guard --case now_cursor --case lock_timeout
python scripts/repro/run.py --dsn-env DE_MYSQL_DSN --case duplicate_source --case upsert_guard --case guard_column_order --case now_cursor --case lock_timeout
```

Output:

```
{"case": "now_cursor", "engine": "postgres", "committed": 2, "naive": 1, "guarded": 2}
{"case": "upsert_guard", "engine": "postgres", "naive_wide_window": "paid/101", "naive_backfill": "placed/99", "guarded_backfill": "paid/101"}
{"case": "duplicate_source", "engine": "postgres", "naive": {"error": "21000"}, "guarded": "paid"}
{"case": "lock_timeout", "engine": "postgres", "error": "55P03", "naive_first_write_kept": false, "guarded_first_write_kept": false}
{"case": "now_cursor", "engine": "mysql", "committed": 2, "naive": 1, "guarded": 2}
{"case": "upsert_guard", "engine": "mysql", "naive_wide_window": "paid/101", "naive_backfill": "placed/99", "guarded_backfill": "paid/101"}
{"case": "guard_column_order", "engine": "mysql", "naive": "None/106", "guarded": "paid/106"}
{"case": "duplicate_source", "engine": "mysql", "naive": "placed", "guarded": "paid"}
{"case": "lock_timeout", "engine": "mysql", "error": 1205, "naive_first_write_kept": true, "guarded_first_write_kept": false}
```

## Decisions, with the arm each one beat

| Decision | Rule | Naive arm, measured | Chosen arm, measured |
|---|---|---|---|
| Dedupe the window on `order_id` by `source_lsn desc, change_id desc` | 5, 8 | Postgres refused the statement (`21000`); MySQL kept `placed` because the source scanned `paid` first | `paid` on both |
| Guard the upsert on `source_lsn` | 8 | A window holding both changes kept `paid/101` without any guard; the hourly backfill shape regressed to `placed/99` | `paid/101` |
| MySQL: version column assigned last | 8 | Version first: `None/106`, the status never moved | `paid/106` |
| Cap the run's end at the oldest open transaction | 9 | 2 rows committed, 1 read: the writer's row carried its transaction start and committed after the run | 2 of 2 read |
| Roll back the unit on a lock timeout | 11 | MySQL kept the first write of the failed run after `commit` | nothing kept |

The guard fixture is the one that matters for review: only the window holding the straggler alone fails a
guard-less upsert. A test whose window also holds the newer change passes with the guard deleted.

## The apply statement

Postgres:

```sql
insert into orders_current as t (order_id, status, source_lsn)
select r.order_id, r.status, r.source_lsn
from (
    select c.order_id, c.status, c.source_lsn,
           row_number() over (partition by c.order_id order by c.source_lsn desc, c.change_id desc) as rn
    from order_changes as c
    where c.loaded_at >= %(start)s and c.loaded_at < %(end)s
) as r
where r.rn = 1
on conflict (order_id) do update
set status = excluded.status, source_lsn = excluded.source_lsn
where excluded.source_lsn > t.source_lsn;
```

MySQL:

```sql
insert into orders_current (order_id, status, source_lsn)
select r.order_id, r.status, r.source_lsn
from (
    select c.order_id, c.status, c.source_lsn,
           row_number() over (partition by c.order_id order by c.source_lsn desc, c.change_id desc) as rn
    from order_changes as c
    where c.loaded_at >= %(start)s and c.loaded_at < %(end)s
) as r
where r.rn = 1
on duplicate key update
    status = if(r.source_lsn > orders_current.source_lsn, r.status, orders_current.status),
    source_lsn = if(r.source_lsn > orders_current.source_lsn, r.source_lsn, orders_current.source_lsn);
```

The run's end is `least(:end, oldest open transaction start)`:

```sql
select min(xact_start) from pg_stat_activity
where datname = current_database() and pid <> pg_backend_pid() and xact_start is not null;

select min(trx_started) - interval 1 second from information_schema.innodb_trx;
```

## Ran / did not run

- Ran: every case above on both containers through `run.py`, and each guard against a mutant that removes it
  (`test_a_guard_removed_from_a_case_changes_what_the_case_returns` in `tests/de/test_sql_standards.py`: the
  inner as-of join, the dropped tie-breaker, the removed upsert guard, the cast column, the one-step day form, the
  session left at +05:30 and the missing dedupe each change what their case returns).
- Did not run: the job at production volume, so there is no runtime or WAL number here; the lookback arm of the
  cursor fork (its cost is arithmetic: lookback over interval).
