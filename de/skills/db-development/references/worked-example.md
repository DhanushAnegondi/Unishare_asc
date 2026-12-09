# Worked example: a fulfilment column on a live orders table

`orders` holds 200,000 rows. The fulfilment service updates `status` per order through a pool of 200 connections at
2,000 requests a second, and its status update times out at 500 ms. A dashboard reads by `region_id` and `created_at`.
The change: add `fulfilled_at`, backfill it for old orders as `created_at + 2 days` (the fulfilment contract),
and decide whether the dashboard index carries `status`.

Inputs and their derivations:
- DDL lock timeout: 200 connections over 2,000 requests a second = 100 ms before every pooled connection is stuck.
- Row-lock budget for a backfill batch: the status update's 500 ms timeout.

## Setup

The four probes share `scripts/rehearse/connect.py`, which opens the database named by `--dsn-env` and exits 2 with
`not run` when that variable is unset. Table `wx_orders` in its own database on each engine.

Postgres 17.12:

```sql
create table wx_orders (id bigint generated always as identity primary key, region_id int not null,
    created_at timestamptz not null, status text not null, placed_at timestamp) with (fillfactor = 80);
insert into wx_orders (region_id, created_at, status, placed_at)
select g % 40, timestamptz '2026-01-01 00:00+00' + g * interval '10 second', 'placed',
       timestamp '2026-01-01' + g * interval '10 second'
from generate_series(1, 200000) as g;
vacuum analyze wx_orders;
```

MySQL 8.4.13:

```sql
create table wx_orders (id bigint auto_increment primary key, region_id int not null,
    created_at datetime(6) not null, status varchar(16) not null);
set session cte_max_recursion_depth = 1000000;
insert into wx_orders (region_id, created_at, status)
with recursive g (n) as (select 1 union all select n + 1 from g where n < 200000)
select n % 40, timestamp '2026-01-01 00:00:00' + interval n * 10 second, 'placed' from g;
analyze table wx_orders;
```

## Run (Postgres)

```
$ python scripts/rehearse/ddl_probe.py --dsn-env DE_PG_DSN --table wx_orders --ddl "alter table wx_orders add column fulfilled_at timestamptz"
{"rewrote": false, "seconds": 0.001, "locks": ["AccessExclusiveLock"]}
$ python scripts/rehearse/ddl_probe.py --dsn-env DE_PG_DSN --table wx_orders --ddl "alter table wx_orders alter column fulfilled_at set default now()"
{"rewrote": false, "seconds": 0.002, "locks": ["AccessExclusiveLock"]}
$ python scripts/rehearse/ddl_probe.py --dsn-env DE_PG_DSN --table wx_orders --ddl "alter table wx_orders add column stamped_at timestamptz default clock_timestamp()"
{"rewrote": true, "seconds": 5.487, "locks": ["AccessExclusiveLock", "ShareLock"]}
$ python scripts/rehearse/ddl_probe.py --dsn-env DE_PG_DSN --table wx_orders --session "set time zone 'UTC'" --ddl "alter table wx_orders alter column placed_at type timestamptz"
{"rewrote": false, "seconds": 0.002, "locks": ["AccessExclusiveLock"]}
$ python scripts/rehearse/ddl_probe.py --dsn-env DE_PG_DSN --table wx_orders --ddl "alter table wx_orders add constraint wx_region_pos check (region_id >= 0)"
{"rewrote": false, "seconds": 0.017, "locks": ["AccessExclusiveLock"]}
$ python scripts/rehearse/lock_probe.py --dsn-env DE_PG_DSN --table wx_orders --hold 3 --reader "select count(*) from wx_orders where id = 7" --ddl "alter table wx_orders add column carrier text"
{"effective_timeout_ms": null, "ddl": "ok", "ddl_seconds": 3.807, "reader_seconds": 3.792}
$ python scripts/rehearse/lock_probe.py --dsn-env DE_PG_DSN --table wx_orders --hold 3 --reader "select count(*) from wx_orders where id = 7" --ddl "alter table wx_orders add column carrier text" --lock-timeout-ms 100
{"effective_timeout_ms": 100, "ddl": {"error": "55P03"}, "ddl_seconds": 0.101, "reader_seconds": 0.089}
$ python scripts/rehearse/lock_probe.py --dsn-env DE_PG_DSN --table wx_orders --hold 3 --reader "select count(*) from wx_orders where id = 7" --ddl "alter table wx_orders add column carrier text" --lock-timeout-ms 1000
{"effective_timeout_ms": 1000, "ddl": {"error": "55P03"}, "ddl_seconds": 1.002, "reader_seconds": 0.987}
$ python scripts/rehearse/batch_trial.py --dsn-env DE_PG_DSN --table wx_orders --key id --set "fulfilled_at = created_at + interval '2 day'" --where "fulfilled_at is null" --sizes 1000,5000,20000 --batches 3 --budget-ms 500
{"size": 1000, "rows": 3000, "median_ms": 92.1, "max_ms": 1103.9, "log_bytes_per_10k": 2266693, "next_key": 3001}
{"size": 5000, "rows": 15000, "median_ms": 181.7, "max_ms": 208.4, "log_bytes_per_10k": 2281560, "next_key": 18001}
{"size": 20000, "rows": 60000, "median_ms": 739.9, "max_ms": 822.9, "log_bytes_per_10k": 2285234, "next_key": 78001}
{"pick": 5000, "budget_ms": 500.0}
$ python scripts/rehearse/write_cost.py --dsn-env DE_PG_DSN --table wx_orders --update "update wx_orders set status = 'shipped' where id = %s" --ids "select id from wx_orders where id % 20 = 3 order by id"
{"updates": 10000, "hot_ratio": 1.0, "wal_bytes_per_10k": 1171200}
```

Then `create index wx_orders_region_created on wx_orders (region_id, created_at) include (status)` and
`vacuum analyze wx_orders`, and the same update pass again:

```
$ python scripts/rehearse/write_cost.py --dsn-env DE_PG_DSN --table wx_orders --update "update wx_orders set status = 'delivered' where id = %s" --ids "select id from wx_orders where id % 20 = 3 order by id"
{"updates": 10000, "hot_ratio": 0.0, "wal_bytes_per_10k": 3173696}
```

## Run (MySQL)

```
$ python scripts/rehearse/ddl_probe.py --dsn-env DE_MYSQL_DSN --table wx_orders --ddl "alter table wx_orders add column fulfilled_at datetime(6), algorithm = instant"
{"rewrote": false, "seconds": 2.104}
$ python scripts/rehearse/ddl_probe.py --dsn-env DE_MYSQL_DSN --table wx_orders --ddl "alter table wx_orders add column stamped_at datetime(6) default (now(6)), algorithm = instant"
{"error": 1845, "seconds": 0.002}
$ python scripts/rehearse/ddl_probe.py --dsn-env DE_MYSQL_DSN --table wx_orders --ddl "alter table wx_orders add column stamped_at datetime(6) default (now(6)), algorithm = copy"
{"rewrote": true, "seconds": 19.894}
$ python scripts/rehearse/lock_probe.py --dsn-env DE_MYSQL_DSN --table wx_orders --hold 3 --reader "select count(*) from wx_orders where id = 7" --ddl "alter table wx_orders add column waited varchar(16), algorithm = instant"
{"effective_timeout_ms": null, "ddl": "ok", "ddl_seconds": 3.609, "reader_seconds": 3.568}
$ python scripts/rehearse/lock_probe.py --dsn-env DE_MYSQL_DSN --table wx_orders --hold 3 --reader "select count(*) from wx_orders where id = 7" --ddl "alter table wx_orders add column carrier varchar(16), algorithm = instant" --lock-timeout-ms 1000
{"effective_timeout_ms": 1000, "ddl": {"error": 1205}, "ddl_seconds": 1.008, "reader_seconds": 0.961}
$ python scripts/rehearse/lock_probe.py --dsn-env DE_MYSQL_DSN --table wx_orders --hold 3 --reader "select count(*) from wx_orders where id = 7" --ddl "alter table wx_orders add column carrier varchar(16), algorithm = instant" --lock-timeout-ms 100
{"effective_timeout_ms": 1000, "ddl": {"error": 1205}, "ddl_seconds": 1.002, "reader_seconds": 0.974}
$ python scripts/rehearse/batch_trial.py --dsn-env DE_MYSQL_DSN --table wx_orders --key id --set "fulfilled_at = created_at + interval 2 day" --where "fulfilled_at is null" --sizes 1000,5000,20000 --batches 3 --budget-ms 500
{"size": 1000, "rows": 3000, "median_ms": 269.9, "max_ms": 962.2, "log_bytes_per_10k": 808490, "next_key": 3001}
{"size": 5000, "rows": 15000, "median_ms": 498.7, "max_ms": 1248.5, "log_bytes_per_10k": 804445, "next_key": 18001}
{"size": 20000, "rows": 60000, "median_ms": 1525.6, "max_ms": 1610.8, "log_bytes_per_10k": 803685, "next_key": 78001}
{"pick": null, "budget_ms": 500.0}
```

## Decisions

| Step | Naive arm | Measured | Chosen |
|---|---|---|---|
| Add the column | `add column fulfilled_at timestamptz default now()`: every old order would read as fulfilled at migration time | nullable add and `set default now()` both `rewrote: false`, under 0.01 s | nullable add, default set after, one transaction |
| Volatile default | `default clock_timestamp()` | `rewrote: true`, 5.49 s holding `AccessExclusiveLock` on 200,000 rows | not used |
| `placed_at` to `timestamptz` | run in the application's session zone | `rewrote: false` under UTC | run with `set time zone 'UTC'` |
| Check constraint | `add constraint ... check (region_id >= 0)` | `rewrote: false` and still `AccessExclusiveLock` for the 0.017 s scan | `not valid`, then `validate`; on a larger table the scan time is the outage |
| Lock timeout | none | reader held 3.79 s behind a 3 s transaction | `lock_timeout = '100ms'`: DDL failed `55P03` at 0.101 s and a reader that arrived while it waited took 0.089 s (1 s: 0.987 s); runner retries |
| Batch size (Postgres) | 10,000 fixed | slowest batch 1,103.9, 208.4, 822.9 ms at 1k, 5k, 20k | 5,000: 40 batches, 40 x 181.7 ms = 7.3 s, 200,000 x 2,281,560 / 10,000 = 45.6 MB of WAL |
| Batch size (MySQL) | 10,000 fixed | slowest batch 962.2 ms even at 1k | none fits 500 ms on this host: no backfill here until commit latency drops |
| Dashboard index | `(region_id, created_at) include (status)` | heap-only 1.0 to 0.0, WAL 1.17 to 3.17 MB per 10k status updates | `(region_id, created_at)` without `status`: the fulfilment write path is the hot one |
| MySQL default | `default (now(6))`, unnamed algorithm | `instant` refused with 1845; `copy` rewrote in 19.9 s | `algorithm = instant` with no default, backfill by trial |
| MySQL lock timeout | unset | reader held 3.57 s | `lock_wait_timeout = 1`: 1205 at 1.0 s, reader 0.96 s; 100 ms ran as 1 s |

One batch of the 1,000-row Postgres trial ran 1,103.9 ms against a median of 92.1 ms, so a single trial on a shared
host can move the pick: the trial batches are the first batches of the real backfill, run on the target at its own
traffic with the final `--set` and resumed from `next_key` (rule 7).

## Ran / did not run

Ran: every command above, verbatim output, on the Postgres 17.12 and MySQL 8.4.13 containers.

Did not run: the dashboard query's plans at the hottest and median region (the index decision rests on write cost
alone here); a replica; the backfill past the trial batches; the not-null step; the trial under concurrent load.
