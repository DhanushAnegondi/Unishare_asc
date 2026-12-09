import re
import time
from datetime import date, datetime, timezone
from decimal import Decimal

PG, MY = "postgres", "mysql"
BOTH = (PG, MY)


def plain(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (date, datetime)):
        return str(value)
    return value


def code(exc):
    if exc.args and isinstance(exc.args[0], int):
        return exc.args[0]
    return getattr(exc, "sqlstate", None) or getattr(exc, "pgcode", None)


def rows(conn, sql, params=None):
    cur = conn.cursor()
    cur.execute(sql, params)
    return cur.fetchall() if cur.description else cur.rowcount


def one(conn, sql, params=None):
    return rows(conn, sql, params)[0][0]


def attempt(db, conn, sql, params=None):
    try:
        return plain(one(conn, sql, params))
    except db.error as exc:
        return {"error": code(exc)}


def session(db, **options):
    conn = db.connect(**options)
    rows(conn, "set time zone 'UTC'" if db.name == PG else "set time_zone = '+00:00'")
    return conn


def table(conn, name, ddl, *values, shared=False):
    rows(conn, f"drop table if exists {name}")
    rows(conn, f"create {'table' if shared else 'temporary table'} {name} ({ddl})")
    if values:
        rows(conn, f"insert into {name} values " + ", ".join(f"({row})" for row in values))


def instant(db):
    return "timestamptz" if db.name == PG else "datetime(6)"


def at(db, text):
    moment = datetime.fromisoformat(text)
    return moment.replace(tzinfo=timezone.utc) if db.name == PG else moment


def fanout(db):
    conn = session(db)
    table(conn, "repro_fo_orders", f"order_id int primary key, customer_id int, placed_at {instant(db)}, amount int",
          "1, 1, '2026-10-05 10:00:00', 100", "2, 1, '2026-10-20 10:00:00', 200",
          "3, 2, '2026-10-10 10:00:00', 50", "4, 3, '2026-10-12 10:00:00', 70")
    table(conn, "repro_fo_segments", f"customer_id int, segment varchar(20), valid_from {instant(db)}, valid_to {instant(db)}",
          "1, 'retail', '2026-01-01', '2026-10-15'", "1, 'wholesale', '2026-10-15', null", "2, 'retail', '2026-01-01', null")
    measure = "select count(*), sum(o.amount) from repro_fo_orders as o"

    def totals(sql):
        count, amount = rows(conn, sql)[0]
        return [int(count), int(amount)]

    return {
        "driving": totals(measure),
        "naive": totals(measure + " join repro_fo_segments as s on s.customer_id = o.customer_id"),
        "guarded": totals(measure + " left join repro_fo_segments as s on s.customer_id = o.customer_id"
                          " and o.placed_at >= s.valid_from and (o.placed_at < s.valid_to or s.valid_to is null)"),
    }


def not_in_null(db):
    conn = session(db)
    table(conn, "repro_ni_customers", "id int", "1", "2", "3")
    table(conn, "repro_ni_blocked", "customer_id int", "2", "null")
    base = "select count(*) from repro_ni_customers as c where "
    return {
        "naive": one(conn, base + "c.id not in (select b.customer_id from repro_ni_blocked as b)"),
        "guarded": one(conn, base + "not exists (select 1 from repro_ni_blocked as b where b.customer_id = c.id)"),
    }


def outer_join_filter(db):
    conn = session(db)
    table(conn, "repro_oj_customers", "id int", "1", "2", "3")
    table(conn, "repro_oj_orders", "customer_id int, status varchar(10)", "1, 'paid'", "2, 'refunded'")
    join = "select count(*) from repro_oj_customers as c left join repro_oj_orders as o on o.customer_id = c.id"
    return {
        "driving": one(conn, "select count(*) from repro_oj_customers"),
        "naive": one(conn, join + " where o.status = 'paid'"),
        "guarded": one(conn, join + " and o.status = 'paid'"),
    }


def business_day(db):
    conn = session(db)
    table(conn, "repro_bd_orders", f"placed_at {instant(db)}", "'2026-10-05 19:30:00'")
    naive, guarded = (
        ("cast(date_trunc('day', placed_at) as date)", "cast(placed_at at time zone 'Asia/Kolkata' as date)")
        if db.name == PG else ("date(placed_at)", "date(convert_tz(placed_at, '+00:00', '+05:30'))")
    )
    return {arm: plain(one(conn, f"select {expr} from repro_bd_orders")) for arm, expr in (("naive", naive), ("guarded", guarded))}


def business_day_timestamp(db):
    conn = session(db)
    table(conn, "repro_bt_orders", "placed_at timestamp", "'2026-10-05 19:30:00'")
    return {arm: plain(one(conn, f"select cast({expr} as date) from repro_bt_orders")) for arm, expr in (
        ("naive", "placed_at at time zone 'Asia/Kolkata'"),
        ("guarded", "placed_at at time zone 'UTC' at time zone 'Asia/Kolkata'"),
    )}


def business_day_session(db):
    conn = session(db)
    table(conn, "repro_bs_orders", "placed_at timestamp(6)", "'2026-10-05 14:00:00'")
    days = {}
    for arm, zone in (("naive", "+05:30"), ("guarded", "+00:00")):
        rows(conn, f"set time_zone = '{zone}'")
        days[arm] = plain(one(conn, "select date(convert_tz(placed_at, '+00:00', '+05:30')) from repro_bs_orders"))
    return days


def bound_plan(db):
    conn = session(db)
    rows(conn, "drop table if exists repro_bp_events")
    rows(conn, "create temporary table repro_bp_events (id int, created_at timestamptz not null)")
    rows(conn, "insert into repro_bp_events select g, timestamptz '2026-01-01 00:00+00' + g * interval '10 second'"
               " from generate_series(1, 200000) as g")
    rows(conn, "create index repro_bp_created on repro_bp_events (created_at)")
    rows(conn, "analyze repro_bp_events")
    day = "date '2026-01-05'"
    predicates = {
        "naive": f"cast(created_at at time zone 'Asia/Kolkata' as date) = {day}",
        "guarded": f"created_at >= {day}::timestamp at time zone 'Asia/Kolkata'"
                   f" and created_at < ({day} + 1)::timestamp at time zone 'Asia/Kolkata'",
    }
    counts, scans = {}, {}
    for arm, predicate in predicates.items():
        query = f"select count(*) from repro_bp_events where {predicate}"
        counts[arm] = one(conn, query)
        plan = " ".join(line[0] for line in rows(conn, "explain " + query))
        scans[arm] = re.search(r"Seq Scan|Index Only Scan|Index Scan|Bitmap Heap Scan", plan).group()
    return {"rows": counts["guarded"], "same_rows": counts["naive"] == counts["guarded"], **scans}


def now_cursor(db):
    conn = session(db)
    stamp = "timestamptz not null default now()" if db.name == PG else "datetime(6) not null default (now(6))"
    table(conn, "repro_nc_loads", f"id int, loaded_at {stamp}", shared=True)
    clock = "select clock_timestamp()" if db.name == PG else "select now(6)"
    oldest_open = (
        "select min(xact_start) from pg_stat_activity where datname = current_database()"
        " and pid <> pg_backend_pid() and xact_start is not null"
        if db.name == PG else
        "select min(trx_started) - interval 1 second from information_schema.innodb_trx"
    )
    read = "select count(*) from repro_nc_loads where loaded_at >= %s and loaded_at < %s"
    start = one(conn, clock)
    rows(conn, "insert into repro_nc_loads (id) values (1)")
    writer = session(db)
    rows(writer, "begin" if db.name == PG else "start transaction")
    rows(writer, "insert into repro_nc_loads (id) values (2)")
    time.sleep(0.2)
    end = one(conn, clock)
    capped = min(end, one(conn, oldest_open) or end)
    naive_first, guarded_first = one(conn, read, (start, end)), one(conn, read, (start, capped))
    rows(writer, "commit")
    later = one(conn, clock)
    return {
        "committed": one(conn, "select count(*) from repro_nc_loads"),
        "naive": naive_first + one(conn, read, (end, later)),
        "guarded": guarded_first + one(conn, read, (capped, later)),
    }


def changes_ranked(where):
    return (
        "select r.order_id, r.status, r.source_lsn from ("
        " select c.order_id, c.status, c.source_lsn, row_number() over ("
        "  partition by c.order_id order by c.source_lsn desc, c.change_id desc) as rn"
        f" from repro_ug_changes as c where {where}) as r where r.rn = 1"
    )


def apply_changes(db, conn, start, end, guarded):
    source = changes_ranked("c.loaded_at >= %s and c.loaded_at < %s")
    if db.name == PG:
        sql = (f"insert into repro_ug_current as t (order_id, status, source_lsn) {source}"
               " on conflict (order_id) do update set status = excluded.status, source_lsn = excluded.source_lsn"
               + (" where excluded.source_lsn > t.source_lsn" if guarded else ""))
    else:
        newer = "r.source_lsn > repro_ug_current.source_lsn"
        assign = (f"status = if({newer}, r.status, repro_ug_current.status),"
                  f" source_lsn = if({newer}, r.source_lsn, repro_ug_current.source_lsn)"
                  if guarded else "status = r.status, source_lsn = r.source_lsn")
        sql = f"insert into repro_ug_current (order_id, status, source_lsn) {source} on duplicate key update {assign}"
    rows(conn, sql, (at(db, start), at(db, end)))


def upsert_guard(db):
    conn = session(db)
    table(conn, "repro_ug_changes", f"change_id int, order_id int, status varchar(10), source_lsn int, loaded_at {instant(db)}",
          "1, 1, 'placed', 100, '2026-11-27 09:00:00'", "2, 1, 'paid', 101, '2026-11-27 10:00:00'",
          "3, 1, 'placed', 99, '2026-11-28 08:00:00'")

    def outcome(windows, guarded):
        table(conn, "repro_ug_current", "order_id int primary key, status varchar(10), source_lsn int")
        for start, end in windows:
            apply_changes(db, conn, start, end, guarded)
        status, lsn = rows(conn, "select status, source_lsn from repro_ug_current where order_id = 1")[0]
        return f"{status}/{lsn}"

    hourly = [("2026-11-27", "2026-11-28"), ("2026-11-28", "2026-11-29")]
    return {
        "naive_wide_window": outcome([("2026-11-27", "2026-11-29")], guarded=False),
        "naive_backfill": outcome(hourly, guarded=False),
        "guarded_backfill": outcome(hourly, guarded=True),
    }


def guard_column_order(db):
    conn = session(db)
    newer = "new.source_lsn > repro_go_current.source_lsn"
    status = f"status = if({newer}, new.status, repro_go_current.status)"
    lsn = f"source_lsn = if({newer}, new.source_lsn, repro_go_current.source_lsn)"

    def outcome(assignments):
        table(conn, "repro_go_current", "order_id int primary key, status varchar(10), source_lsn int", "4, null, 105")
        rows(conn, "insert into repro_go_current (order_id, status, source_lsn) values (4, 'paid', 106) as new"
                   f" on duplicate key update {assignments}")
        found, found_lsn = rows(conn, "select status, source_lsn from repro_go_current where order_id = 4")[0]
        return f"{found}/{found_lsn}"

    return {"naive": outcome(f"{lsn}, {status}"), "guarded": outcome(f"{status}, {lsn}")}


def duplicate_source(db):
    conn = session(db)
    table(conn, "repro_ds_source", "change_id int, order_id int, status varchar(10), source_lsn int",
          "2, 1, 'paid', 101", "1, 1, 'placed', 100")
    upsert = ("on conflict (order_id) do update set status = excluded.status, source_lsn = excluded.source_lsn"
              if db.name == PG else "on duplicate key update status = r.status, source_lsn = r.source_lsn")
    deduped = ("select r.order_id, r.status, r.source_lsn from (select s.*, row_number() over ("
               "partition by s.order_id order by s.source_lsn desc, s.change_id desc) as rn from repro_ds_source as s) as r"
               " where r.rn = 1")

    def outcome(source):
        table(conn, "repro_ds_current", "order_id int primary key, status varchar(10), source_lsn int")
        try:
            rows(conn, f"insert into repro_ds_current (order_id, status, source_lsn) {source} {upsert}")
        except db.error as exc:
            return {"error": code(exc)}
        return one(conn, "select status from repro_ds_current where order_id = 1")

    return {
        "naive": outcome("select r.order_id, r.status, r.source_lsn from repro_ds_source as r"),
        "guarded": outcome(deduped),
    }


def lock_timeout(db):
    conn = session(db)
    table(conn, "repro_lt_ledger", "id int primary key, v int", "1, 0", "2, 0", shared=True)
    holder = session(db)
    rows(holder, "begin" if db.name == PG else "start transaction")
    rows(holder, "update repro_lt_ledger set v = 9 where id = 2")
    result = {}
    for arm, after_error in (("naive", "commit"), ("guarded", "rollback")):
        rows(conn, "update repro_lt_ledger set v = 0 where id = 1")
        job = session(db)
        if db.name == PG:
            rows(job, "begin")
            rows(job, "set local lock_timeout = '200ms'")
        else:
            rows(job, "set session innodb_lock_wait_timeout = 1")
            rows(job, "start transaction")
        rows(job, "update repro_lt_ledger set v = 1 where id = 1")
        try:
            rows(job, "update repro_lt_ledger set v = 1 where id = 2")
        except db.error as exc:
            result["error"] = code(exc)
        rows(job, after_error)
        job.close()
        result[f"{arm}_first_write_kept"] = one(conn, "select v from repro_lt_ledger where id = 1") == 1
    rows(holder, "rollback")
    return result


def hash_key(db):
    conn = session(db)
    table(conn, "repro_hk_names", "a varchar(5), b varchar(5), c varchar(5)", "'a', null, 'b'", "'a', '', 'b'", "'ab', null, null")
    typed = "row(a, b, c)::text" if db.name == PG else "json_array(a, b, c)"

    def keys(expr):
        distinct, nulls = rows(conn, f"select count(distinct k), sum(case when k is null then 1 else 0 end)"
                                     f" from (select md5({expr}) as k from repro_hk_names) as h")[0]
        return int(distinct), int(nulls)

    naive_distinct, naive_nulls = keys("concat(a, b, c)")
    return {"rows": 3, "naive_distinct": naive_distinct, "naive_null_keys": naive_nulls, "guarded_distinct": keys(typed)[0]}


def implicit_cast(db):
    conn = session(db)
    table(conn, "repro_ic_ids", "id bigint", "9007199254740993")
    table(conn, "repro_ic_refs", "ref varchar(20)", "'9007199254740992'")
    join = "select count(*) from repro_ic_ids as a join repro_ic_refs as b on a.id = "
    return {
        "naive": attempt(db, conn, join + "b.ref"),
        "guarded": one(conn, join + ("cast(b.ref as bigint)" if db.name == PG else "cast(b.ref as signed)")),
    }


def dedup_tie(db):
    conn = session(db)
    table(conn, "repro_dt_first", "k int, updated_at int, change_id int, v varchar(5)", "1, 5, 1, 'x'", "1, 5, 2, 'y'")
    table(conn, "repro_dt_second", "k int, updated_at int, change_id int, v varchar(5)", "1, 5, 2, 'y'", "1, 5, 1, 'x'")

    def survivors(order):
        return [one(conn, f"select v from (select t.v, row_number() over (partition by t.k order by {order}) as rn"
                          f" from {name} as t) as r where r.rn = 1") for name in ("repro_dt_first", "repro_dt_second")]

    return {"naive": survivors("t.updated_at desc"), "guarded": survivors("t.updated_at desc, t.change_id desc")}


def running_total_ties(db):
    conn = session(db)
    table(conn, "repro_rt_payments", "id int, ts int, amount int", "1, 1, 10", "2, 1, 20", "3, 2, 5")

    def totals(frame):
        return [int(r[0]) for r in rows(conn, f"select sum(p.amount) over ({frame}) from repro_rt_payments as p order by p.id")]

    return {"naive": totals("order by p.ts"), "guarded": totals("order by p.ts, p.id rows between unbounded preceding and current row")}


def average_order_value(db):
    conn = session(db)
    table(conn, "repro_aov_orders", "order_id int", "1", "2")
    table(conn, "repro_aov_items", "order_id int, amount_paise int", "1, 100", "1, 301", "2, 200")
    joined = " from repro_aov_orders as o join repro_aov_items as i on i.order_id = o.order_id"
    total = "sum(i.amount_paise)::numeric" if db.name == PG else "sum(i.amount_paise)"
    return {
        "avg_of_items": plain(one(conn, "select avg(i.amount_paise)" + joined)),
        "int_division": plain(one(conn, "select sum(i.amount_paise) / count(distinct o.order_id)" + joined)),
        "guarded": plain(one(conn, f"select round({total} / count(distinct o.order_id), 2)" + joined)),
    }


def affected_rows(db):
    conn = session(db)
    table(conn, "repro_ar_leases", "id int primary key, lease_until int", "1, 5", shared=True)
    renew = "update repro_ar_leases set lease_until = 5 where id = 1"
    if db.name == MY:
        from pymysql.constants import CLIENT
        matched = session(db, client_flag=CLIENT.FOUND_ROWS)
    else:
        matched = session(db)
    return {"naive": rows(conn, renew), "guarded": rows(matched, renew)}


def snapshot(db):
    conn = session(db)
    table(conn, "repro_ss_source", "amount int", "10", "20", shared=True)

    def totals_agree(begin):
        rows(conn, "delete from repro_ss_source where amount = 5")
        job = session(db)
        for statement in begin:
            rows(job, statement)
        facts = one(job, "select sum(amount) from repro_ss_source")
        rows(conn, "insert into repro_ss_source values (5)")
        control = one(job, "select sum(amount) from repro_ss_source")
        rows(job, "commit")
        job.close()
        return facts == control

    if db.name == PG:
        naive, guarded = ["begin isolation level read committed"], ["begin isolation level repeatable read"]
    else:
        naive = ["set session transaction isolation level read committed", "start transaction"]
        guarded = ["set session transaction isolation level repeatable read", "start transaction with consistent snapshot"]
    return {"naive_equal": totals_agree(naive), "guarded_equal": totals_agree(guarded)}


def pad_space(db):
    conn = session(db)

    def paid(collation):
        table(conn, "repro_ps_orders", f"status varchar(10) collate {collation}", "'paid'", "'paid '")
        return one(conn, "select count(*) from repro_ps_orders where status = 'paid'")

    return {"naive": paid("utf8mb4_unicode_ci"), "guarded": paid("utf8mb4_0900_bin")}


def row_text_zone(db):
    conn = db.connect()
    table(conn, "repro_rz_rows", "paid_at timestamptz, amount numeric(12, 2)", "'2026-10-05 19:30:00+00', 1.50")
    raw = "select md5(row(paid_at, amount)::text) from repro_rz_rows"
    fixed = ("select md5(row(to_char(paid_at at time zone 'UTC', 'YYYY-MM-DD\"T\"HH24:MI:SS.US'),"
             " to_char(amount, 'FM999999999990.00'))::text) from repro_rz_rows")
    hashes = {}
    for zone in ("UTC", "Asia/Kolkata"):
        rows(conn, f"set time zone '{zone}'")
        hashes[zone] = (one(conn, raw), one(conn, fixed))
    return {"naive_same": hashes["UTC"][0] == hashes["Asia/Kolkata"][0],
            "guarded_same": hashes["UTC"][1] == hashes["Asia/Kolkata"][1]}


def analyze_rollback(db):
    conn = session(db)
    table(conn, "repro_an_rows", "id bigint generated always as identity, v int")
    before = one(conn, "select last_value from repro_an_rows_id_seq")
    rows(conn, "begin")
    rows(conn, "explain (analyze) insert into repro_an_rows (v) select g from generate_series(1, 5) as g")
    rows(conn, "rollback")
    return {"sequence_before": before, "sequence_after": one(conn, "select last_value from repro_an_rows_id_seq")}


def advisory_lock(db):
    owner, other = session(db), session(db)
    if db.name == PG:
        take, release = "select pg_try_advisory_lock(7301, 42)", "select pg_advisory_unlock(7301, 42)"
    else:
        take, release = "select get_lock('repro_job_42', 0)", "select release_lock('repro_job_42')"
    result = {"first": one(owner, take), "second": one(other, take), "release_by_other": one(other, release)}
    one(owner, release)
    result["after_release"] = one(other, take)
    one(other, release)
    return result


CASES = {
    "fanout": (fanout, BOTH),
    "not_in_null": (not_in_null, BOTH),
    "outer_join_filter": (outer_join_filter, BOTH),
    "business_day": (business_day, BOTH),
    "business_day_timestamp": (business_day_timestamp, (PG,)),
    "business_day_session": (business_day_session, (MY,)),
    "bound_plan": (bound_plan, (PG,)),
    "now_cursor": (now_cursor, BOTH),
    "upsert_guard": (upsert_guard, BOTH),
    "guard_column_order": (guard_column_order, (MY,)),
    "duplicate_source": (duplicate_source, BOTH),
    "lock_timeout": (lock_timeout, BOTH),
    "hash_key": (hash_key, BOTH),
    "implicit_cast": (implicit_cast, BOTH),
    "dedup_tie": (dedup_tie, BOTH),
    "running_total_ties": (running_total_ties, BOTH),
    "average_order_value": (average_order_value, BOTH),
    "affected_rows": (affected_rows, BOTH),
    "snapshot": (snapshot, BOTH),
    "pad_space": (pad_space, (MY,)),
    "row_text_zone": (row_text_zone, (PG,)),
    "analyze_rollback": (analyze_rollback, (PG,)),
    "advisory_lock": (advisory_lock, BOTH),
}


def generic_plan(db, conn):
    return len(rows(conn, "explain (generic_plan) select relname from pg_class where oid = $1")) > 0


def explain_analyze_update_runs(db, conn):
    table(conn, "repro_ea_rows", "id int primary key, v int", "1, 1")
    rows(conn, "explain analyze update repro_ea_rows set v = 2 where id = 1")
    return one(conn, "select v from repro_ea_rows where id = 1") == 2


def read_committed_statement_binlog(db, conn):
    table(conn, "repro_rc_rows", "id int primary key", shared=True)
    probe = session(db)
    rows(probe, "set session binlog_format = 'STATEMENT'")
    rows(probe, "set session transaction isolation level read committed")
    try:
        rows(probe, "insert into repro_rc_rows values (1)")
        return "inserted"
    except db.error as exc:
        return {"error": code(exc)}
    finally:
        probe.close()


DIALECT = {
    "concat_null": ("select concat('a', null, 'b')",) * 2,
    "concat_ws_null": ("select concat_ws('|', 'a', null, 'b')",) * 2,
    "pipes": ("select 'a' || 'b'",) * 2,
    "cast_char": ("select cast(12345 as char)",) * 2,
    "int_division": ("select 7 / 2",) * 2,
    "division_by_zero": ("select 1 / 0",) * 2,
    "division_nullif": ("select 1 / nullif(0, 0)",) * 2,
    "divide_then_multiply": ("select 1.0 / 3 * 3",) * 2,
    "null_safe_equal": ("select null::int is not distinct from null::int", "select null <=> null"),
    "is_distinct_from": ("select 1 is distinct from 1",) * 2,
    "row_as_text": ("select row('a', null::text, '')::text", "select json_array('a', null, '')"),
    "case_compare": ("select 'ABC' = 'abc'", "select 'ABC' = 'abc' collate utf8mb4_0900_ai_ci"),
    "trailing_space_0900": ("select 'paid '::text = 'paid'", "select 'paid ' = 'paid' collate utf8mb4_0900_ai_ci"),
    "trailing_space_legacy": (None, "select 'paid ' = 'paid' collate utf8mb4_general_ci"),
    "trailing_space_bin": (None, "select 'paid ' = 'paid' collate utf8mb4_bin"),
    "string_number": ("select '123abc' = 123",) * 2,
    "big_id_text_number": ("select '9007199254740993'::text = 9007199254740992",
                           "select cast('9007199254740993' as char) = 9007199254740992"),
    "business_day": ("select cast(timestamptz '2026-10-05 19:30:00+00' at time zone 'Asia/Kolkata' as date)",
                     "select date(convert_tz('2026-10-05 19:30:00', '+00:00', '+05:30'))"),
    "except_all": ("select count(*) from ((select 1 as x union all select 1) except all (select 1)) as d",) * 2,
    "datetime_fraction_rounds": (None, "select cast('2026-10-31 23:59:59.9999996' as datetime(6))"),
    "now_text_length": (None, "select length(cast(now() as char))"),
    "trx_started_type": (None, "select concat(data_type, '/', coalesce(datetime_precision, 0)) from information_schema.columns"
                               " where table_schema = 'information_schema' and table_name = 'INNODB_TRX'"
                               " and column_name = 'trx_started'"),
    "generic_plan": (generic_plan, None),
    "explain_analyze_update_runs": (None, explain_analyze_update_runs),
    "read_committed_statement_binlog": (None, read_committed_statement_binlog),
}


def dialect(db, conn, topic):
    probe = DIALECT[topic][0 if db.name == PG else 1]
    if probe is None:
        return None, False
    return (probe(db, conn) if callable(probe) else attempt(db, conn, probe)), True
