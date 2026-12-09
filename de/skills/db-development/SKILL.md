---
name: db-development
description: "Change a live Postgres or MySQL schema without blocking writers: migrations, indexes, grants. Use for DDL or a slow OLTP query."
---
# Database development

Decides how a Postgres or MySQL schema changes under traffic: what old rows get, which lock each step takes, how long writers wait, which index pays for its writes. Query behaviour of these types: `sql-standards`. Erasure and access proof: `data-governance`.

## Refuse
- A concurrent index build under a statement timeout: the cancel leaves an invalid index that `create index concurrently if not exists` then skips (drop and rebuild). Lifts when the timeout is above the build time measured on a copy.
- A destructive contract step (drop, rename, `not null`) while a reader of the old shape exists. Lifts when the reader list is checked empty.
- Dropping an index on scan counts from the primary alone: replicas count their own scans. Lifts when every node shows zero.
- Partitioning a table that fits in memory. Lifts when retention drops partitions or pruning is measured on the dominant query.
- Comment lines or docstrings in delivered migrations or scripts: the why goes in the reply, a known limit in a test name. Lifts when the files beside it carry comments.

## Rules
1. Say what existing rows get. `add column created_at timestamptz default now()` stamps every old row with the ALTER time (1,000 rows, 1 value) without a rewrite; MySQL `default current_timestamp(6)` does the same, instant. An insert-time column arrives nullable, then `set default now()`, in one transaction; old rows stay NULL or are backfilled from a named source. Flip: the stamp is right when the column means "known since". Check: `count(distinct created_at)` over old rows.
2. Check every alter on a full-size copy with `ddl_probe.py`: file node, seconds, lock modes held. The variable is seconds under the exclusive lock, rewrite or scan: Postgres `default clock_timestamp()` rewrote 200,000 rows; `int` to `bigint` rewrites; `timestamp` to `timestamptz` rewrites unless the session zone is UTC; `add constraint check` and `set not null` rewrote nothing and still scanned under `AccessExclusiveLock`. A rewrite needs free space for a second copy. Flip: no session touches the table meanwhile.
3. MySQL alters name the algorithm: `algorithm = instant` refused an expression default (1845) and `inplace` refused a type change (1846); unnamed, both copy (20 s for 200,000 rows). DDL commits the open transaction, so one DDL per file and no data change beside it.
4. Every DDL sets a lock timeout and the runner retries with backoff: a DDL waiting for its lock queues every later statement. A 3 s read transaction held a reader 3.8 s behind a waiting `add column`; with a timeout the DDL fails `55P03` at the timeout, and every statement arriving meanwhile waits up to that timeout, again on each retry (100 ms: reader 0.09 s; 1 s: 0.99 s). Timeout = pool connections over peak requests per second, capped by the writer's latency budget; the reply names both inputs, or the value assumed. MySQL `lock_wait_timeout` is whole seconds: 100 ms ran as 1 s (reader 0.97 s). Check: `lock_probe.py`.
5. Expand, deploy, backfill, contract: the shape change and the code change ship in separate releases, and the contract step waits for the last reader of the old shape (replicas, CDC consumers, prepared statements, `select *`). A prepared `select *` failed `0A000` after a column was added. Flip: one service owns every reader and deploys with the change.
6. Each migration names its reverse before it runs: a reverse file rehearsed on a copy, or why there is none. Dropping an expanded column destroys the values written since and breaks code already reading it (10 values, then 42703), so the reverse of an expand is the code rollback with the shape left in place; a contract or type change keeps the old shape until its reverse has run on a copy.
7. Backfills walk the key in batches sized by `batch_trial.py`: the largest size whose slowest batch stays inside the row-lock budget, the timeout of the statement waiting on those rows. On the target the trial batches are the first batches of the real backfill: run it with the final `--set`, resume from `next_key`. Write projected duration (rows over size times median) and log bytes before the run. A derived value comes from its source as of the row's own time. Indexes on the column are built after. Check: the trial output.
8. Constraints arrive `not valid`, then `validate`: the first takes `AccessExclusiveLock` and skips old rows, the second checks them under `ShareUpdateExclusiveLock` while inserts run. MySQL `foreign_key_checks = 0` allows an inplace foreign key and keeps orphans: run the orphan query after.
9. An index is chosen by executed plans at the hottest and the median parameter, and its write cost measured with `write_cost.py`. An updated column in the index, key or `include`, ends heap-only updates: 1.0 to 0.0 and 1.17 to 3.17 MB of WAL per 10k updates. Flip: reads saved outweigh the measured writes.
10. Queue claims use `for update skip locked`: the second worker took row 2 instead of waiting on row 1. A claim that hits a lock wait is retried by the caller. Flip: strict FIFO or per-key order needs a plain `for update` or one consumer.
11. OLTP keys are an identity or a time-ordered UUID in `uuid` or `binary(16)`; MySQL `uuid_to_bin(u, 1)` reorders a version 7 UUID: store `uuid_to_bin(u)`. An `int` key alerts when ids left over ids per day is under the days a measured `bigint` rewrite needs.
12. Row security binds the owner only under `force row level security` (2 rows, then 1); a view applies it to the caller only with `security_invoker = true` (2 rows, then 1). Future tables get grants from `alter default privileges`, else `42501`.

## Forks to measure
Protocol: `pipeline-change`.
- Batch size: 1k, 5k, 20k. Metric: slowest batch against the row-lock budget, then log bytes per 10k. Tie: the smaller size.
- Index shape: plain, covering (`include`), column order. Metric: plan time at the hottest and median parameter, heap-only ratio, WAL per 10k writes. Tie: the plain index.

## Checklist
- [ ] Migration states what old rows get; `count(distinct col)` over them shown
- [ ] `ddl_probe.py` output for every alter on a full-size copy: no rewrite or scan under the exclusive lock, or a timed, scheduled one
- [ ] Every DDL sets `lock_timeout` or `lock_wait_timeout` from pool size over request rate or a stated assumption; the runner retries
- [ ] MySQL alters name `algorithm`, one DDL per file; shape and code ship in separate releases, old-shape readers listed first
- [ ] Reverse named: the reverse file applied and re-applied forward on a copy, or the reason it stays
- [ ] `batch_trial.py` output, projected duration and log bytes in the change
- [ ] Constraints `not valid` then `validate`; MySQL orphan query returns 0 rows
- [ ] New index: plans at hottest and median parameter, `write_cost.py` output, no row in `pg_index where not indisvalid`
- [ ] Row-security tables forced, views `security_invoker`, default privileges for the reader role
- [ ] `rg -n '^\s*(--|#|/\*)|"""' <files>` prints nothing and `git status --short` lists only the migration, its reverse and its test

## References
[Worked example](references/worked-example.md): a fulfilment column on a live orders table, both engines. [Failure modes](references/failure-modes.md).

```
cd ${CLAUDE_SKILL_DIR}
python scripts/rehearse/ddl_probe.py --dsn-env DE_PG_DSN --table orders --ddl "alter table orders ..."
python scripts/rehearse/lock_probe.py --dsn-env DE_PG_DSN --table orders --ddl "..." --reader "select ..." --lock-timeout-ms 100
python scripts/rehearse/batch_trial.py --dsn-env DE_PG_DSN --table orders --key id --set "..." --budget-ms 500
python scripts/rehearse/write_cost.py --dsn-env DE_PG_DSN --table orders --update "update orders set ... where id = %s" --ids "select id ..."
```
