import argparse
import json
import statistics
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

import duckdb

RUNS = 3

KEY_SETUP = """
create table dim_customer as
select c as customer_id, v as version, md5_number(c::varchar || '|' || v::varchar) as customer_key,
       ['smb', 'mid', 'enterprise'][1 + (c * 7 + v) % 3] as segment,
       case when v = 0 then timestamp '1900-01-01' else timestamp '2025-01-01' + to_days(v * 91 + c % 30) end as valid_from,
       case when v = {versions} - 1 then timestamp '9999-12-31' else timestamp '2025-01-01' + to_days((v + 1) * 91 + c % 30) end as valid_to
from range({customers}) as a(c), range({versions}) as b(v);

create table fct_order as
select i as order_id, hash(i) % {customers} as customer_id,
       timestamp '2025-01-01' + to_seconds(hash(i * 3) % 31536000) as order_at,
       hash(i * 7) % 10000 as amount_minor
from range({facts}) as t(i);
"""

PRECOMPUTE = """
create or replace table fct_order_keyed as
select f.*, d.customer_key
from fct_order as f
join dim_customer as d on d.customer_id = f.customer_id and f.order_at >= d.valid_from and f.order_at < d.valid_to
"""

KEY_QUERIES = {
    "precomputed key": """
        select d.segment, sum(f.amount_minor) from fct_order_keyed as f join dim_customer as d using (customer_key)
        where f.order_at >= timestamp '2025-06-01' and f.order_at < timestamp '2025-07-01' group by 1 order by 1""",
    "range join": """
        select d.segment, sum(f.amount_minor) from fct_order as f
        join dim_customer as d on d.customer_id = f.customer_id and f.order_at >= d.valid_from and f.order_at < d.valid_to
        where f.order_at >= timestamp '2025-06-01' and f.order_at < timestamp '2025-07-01' group by 1 order by 1""",
}

CORRECTION = """
update dim_customer set valid_from = valid_from - interval 20 day where customer_id % 100 = 0 and version = 2;
update dim_customer set valid_to = valid_to - interval 20 day where customer_id % 100 = 0 and version = 1;
"""

STALE = """
select count(*) from fct_order_keyed as f join dim_customer as d using (customer_key)
where not (f.order_at >= d.valid_from and f.order_at < d.valid_to)
"""

RERESOLVE = """
update fct_order_keyed as f set customer_key = d.customer_key
from dim_customer as d
where d.customer_id = f.customer_id and f.order_at >= d.valid_from and f.order_at < d.valid_to
  and f.customer_id % 100 = 0 and f.customer_key <> d.customer_key
"""

SNAPSHOT_SETUP = """
create table balance_range as
with changes as (
    select a as account_id, date '2025-01-01' + cast(d as integer) as valid_from, hash(a * 1000003 + d) % 100000 as balance_minor
    from range({accounts}) as x(a), range({days}) as y(d)
    where d = 0 or hash(a * 7919 + d) % 10000 < {per_ten_thousand}
)
select account_id, valid_from,
       coalesce(lead(valid_from) over (partition by account_id order by valid_from), date '9999-12-31') as valid_to,
       balance_minor
from changes;

create table balance_snapshot as
select r.account_id, s.day, r.balance_minor
from balance_range as r
join (select date '2025-01-01' + cast(d as integer) as day from range({days}) as t(d)) as s
  on s.day >= r.valid_from and s.day < r.valid_to;

create table month_end as
select day from (select last_day(date '2025-01-01' + to_months(m)) as day from range(12) as t(m))
where day < date '2025-01-01' + {days};
"""

SNAPSHOT_QUERIES = {
    "periodic snapshot": """
        select s.day, s.account_id % 4 as segment, sum(s.balance_minor) from balance_snapshot as s
        join month_end as m on m.day = s.day group by 1, 2 order by 1, 2""",
    "range table": """
        select m.day, r.account_id % 4 as segment, sum(r.balance_minor) from balance_range as r
        join month_end as m on m.day >= r.valid_from and m.day < r.valid_to group by 1, 2 order by 1, 2""",
}


@dataclass(frozen=True)
class Arm:
    name: str
    rows: int
    cpu_ms: list
    result: list

    @property
    def median_ms(self):
        return statistics.median(self.cpu_ms)


def connect():
    con = duckdb.connect()
    con.execute("set threads = 2")
    con.execute("set memory_limit = '1GB'")
    return con


def cpu_seconds(profile):
    data = json.loads(profile.read_text(encoding="utf-8"))
    return data["cpu_time"] if "cpu_time" in data else data["query"]["cpu_time"]


def measured(con, sql, folder):
    profile = Path(folder) / "profile.json"
    con.execute("pragma enable_profiling = 'json'")
    con.execute(f"pragma profiling_output = '{profile.as_posix()}'")
    result = con.execute(sql).fetchall()
    con.execute("pragma disable_profiling")
    return result, cpu_seconds(profile) * 1000


def run_arm(con, name, sql, table, folder):
    con.execute(sql).fetchall()
    runs = [measured(con, sql, folder) for _ in range(RUNS)]
    rows = con.execute(f"select count(*) from {table}").fetchone()[0]
    return Arm(name, rows, [round(ms, 2) for _, ms in runs], runs[0][0])


def key_fork(customers, versions, facts):
    con = connect()
    con.execute(KEY_SETUP.format(customers=customers, versions=versions, facts=facts))
    with tempfile.TemporaryDirectory() as folder:
        _, precompute_ms = measured(con, PRECOMPUTE, folder)
        before = [run_arm(con, name, sql, table, folder) for (name, sql), table in zip(KEY_QUERIES.items(), ("fct_order_keyed", "fct_order"))]
        con.execute(CORRECTION)
        stale = con.execute(STALE).fetchone()[0]
        _, reresolve_ms = measured(con, RERESOLVE, folder)
        stale_after = con.execute(STALE).fetchone()[0]
        after = [run_arm(con, name, sql, table, folder) for (name, sql), table in zip(KEY_QUERIES.items(), ("fct_order_keyed", "fct_order"))]
    con.close()
    return {"arms": before, "after_correction": after, "precompute_ms": round(precompute_ms, 2),
            "stale_after_correction": stale, "reresolve_ms": round(reresolve_ms, 2), "stale_after_reresolve": stale_after}


def snapshot_fork(accounts, days, change_rate):
    con = connect()
    con.execute(SNAPSHOT_SETUP.format(accounts=accounts, days=days, per_ten_thousand=round(change_rate * 10000)))
    with tempfile.TemporaryDirectory() as folder:
        arms = [run_arm(con, name, sql, table, folder) for (name, sql), table in zip(SNAPSHOT_QUERIES.items(), ("balance_snapshot", "balance_range"))]
    con.close()
    return {"arms": arms}


def show(arms):
    gate = "equal" if all(a.result == arms[0].result for a in arms) else "DIFFERENT"
    for a in arms:
        print(f"  {a.name:18} rows {a.rows:>10}  cpu_ms median {a.median_ms:>8.2f}  runs {a.cpu_ms}  output {gate}")
    return gate == "equal"


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("fork", choices=["key", "snapshot"])
    parser.add_argument("--customers", type=int, default=100_000)
    parser.add_argument("--versions", type=int, default=4)
    parser.add_argument("--facts", type=int, default=2_000_000)
    parser.add_argument("--accounts", type=int, default=20_000)
    parser.add_argument("--days", type=int, default=365)
    parser.add_argument("--change-rate", type=float, default=0.02)
    args = parser.parse_args(argv)
    print(f"duckdb {duckdb.__version__}, threads 2, {RUNS} runs per arm after one warm-up")
    if args.fork == "key":
        out = key_fork(args.customers, args.versions, args.facts)
        print(f"precompute load {out['precompute_ms']} ms cpu")
        ok = show(out["arms"])
        print(f"backdated correction on 1% of customers: stale keys {out['stale_after_correction']}, "
              f"re-resolve {out['reresolve_ms']} ms cpu, stale after {out['stale_after_reresolve']}")
        ok = show(out["after_correction"]) and ok and out["stale_after_reresolve"] == 0
    else:
        ok = show(snapshot_fork(args.accounts, args.days, args.change_rate)["arms"])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
