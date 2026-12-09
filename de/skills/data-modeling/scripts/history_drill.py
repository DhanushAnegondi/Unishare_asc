import argparse
import random
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta

import duckdb

SEED = 20261129
SENTINEL = datetime(1900, 1, 1)
OPEN_END = datetime(9999, 12, 31)
SEGMENTS = ("smb", "mid", "enterprise")
SNAPSHOTS = [datetime(2026, m, 1) for m in (3, 4, 5, 6)]
IN_CRM_FROM_START = range(1, 38)
LATE_IN_CRM = 38
LATE_FROM = datetime(2026, 5, 1)
NEVER_IN_CRM = (39, 40)
ORDERS = 300
NO_CUSTOMER_ORDERS = 5
FIRST_ORDER = datetime(2026, 1, 1)
ORDER_SPAN_SECONDS = 181 * 86400
ARMS = {
    "snapshot-start": ("snapshot", "event_time"),
    "current-flag": ("back_extended", "current_flag"),
    "back-extended": ("back_extended", "event_time"),
}


@dataclass(frozen=True)
class Outcome:
    arm: str
    facts: int
    known_on_unknown: int
    on_inferred: int
    orphans: int
    stale: int


def crm_rows(rng):
    rows = []
    for customer in IN_CRM_FROM_START:
        segment = rng.choice(SEGMENTS)
        for at in SNAPSHOTS:
            if at != SNAPSHOTS[0] and rng.random() < 0.3:
                segment = rng.choice([s for s in SEGMENTS if s != segment])
            rows.append((customer, segment, at))
    rows += [(LATE_IN_CRM, "mid", at) for at in SNAPSHOTS if at >= LATE_FROM]
    return rows


def order_rows(rng):
    rows = []
    for order_id in range(1, ORDERS + 1):
        customer = None if order_id <= NO_CUSTOMER_ORDERS else rng.randint(1, 40)
        at = FIRST_ORDER + timedelta(seconds=rng.randrange(ORDER_SPAN_SECONDS))
        rows.append((order_id, customer, at, rng.randint(500, 50000)))
    return rows


def dataset(seed=SEED):
    rng = random.Random(seed)
    crm, orders = crm_rows(rng), order_rows(rng)
    segment = {(c, at): s for c, s, at in crm}
    changed = min(c for c in IN_CRM_FROM_START if segment[(c, SNAPSHOTS[0])] != segment[(c, SNAPSHOTS[1])])
    return crm, orders + [(ORDERS + 1, changed, SNAPSHOTS[1], 1000)]


KEY = "md5_number(cast({id} as varchar) || '|' || strftime({at}, '%Y-%m-%dT%H:%M:%S'))"

DIM = """
create or replace table dim_customer as
with flagged as (
    select customer_id, segment, snapshot_at,
           row_number() over w as seq,
           lag(segment) over w as prior_segment
    from crm_snapshot
    where snapshot_at <= ?
    window w as (partition by customer_id order by snapshot_at)
),
versions as (
    select customer_id, segment,
           case when seq = 1 and ? then ?::timestamp else snapshot_at end as valid_from
    from flagged
    where seq = 1 or segment is distinct from prior_segment
)
select {key} as customer_key, customer_id, segment, valid_from,
       coalesce(lead(valid_from) over (partition by customer_id order by valid_from), ?::timestamp) as valid_to,
       false as is_inferred
from versions
""".format(key=KEY.format(id="customer_id", at="valid_from"))

INFERRED = """
insert into dim_customer
select {key}, customer_id, 'Unknown', ?::timestamp, ?::timestamp, customer_id <> -1
from (select distinct customer_id from orders where customer_id is not null union select -1) as missing
where not exists (select 1 from dim_customer as d where d.customer_id = missing.customer_id)
""".format(key=KEY.format(id="customer_id", at="?::timestamp"))

RESOLVE = {
    "event_time": "o.order_at >= d.valid_from and o.order_at < d.valid_to",
    "current_flag": "d.valid_to = ?::timestamp",
}

FACT = """
insert into fct_order
select o.order_id, o.customer_id, coalesce(d.customer_key, u.customer_key), o.order_at, o.amount_minor
from orders as o
left join dim_customer as d on d.customer_id = o.customer_id and {resolve}
cross join (select customer_key from dim_customer where customer_id = -1) as u
where o.order_at >= ? and o.order_at < ?
"""

MEASURES = """
select
    (select count(*) from fct_order),
    (select count(*) from fct_order as f join dim_customer as d using (customer_key)
     where d.customer_id = -1 and f.customer_id in (select customer_id from crm_snapshot)),
    (select count(*) from fct_order as f join dim_customer as d using (customer_key) where d.is_inferred),
    (select count(*) from fct_order as f
     where not exists (select 1 from dim_customer as d where d.customer_key = f.customer_key)),
    (select count(*) from fct_order as f join dim_customer as d using (customer_key)
     where not (f.order_at >= d.valid_from and f.order_at < d.valid_to))
"""


def load(con, crm, orders):
    con.execute("create table crm_snapshot (customer_id integer, segment varchar, snapshot_at timestamp)")
    con.execute("create table orders (order_id integer, customer_id integer, order_at timestamp, amount_minor bigint)")
    con.executemany("insert into crm_snapshot values (?, ?, ?)", crm)
    con.executemany("insert into orders values (?, ?, ?, ?)", orders)
    con.execute("create table fct_order (order_id integer, customer_id integer, customer_key uhugeint, order_at timestamp, amount_minor bigint)")


def build_dim(con, through, first_version):
    con.execute(DIM, [through, first_version == "back_extended", SENTINEL, OPEN_END])
    con.execute(INFERRED, [SENTINEL, SENTINEL, OPEN_END])


def load_facts(con, resolve, start, end):
    params = [OPEN_END] if resolve == "current_flag" else []
    con.execute(FACT.format(resolve=RESOLVE[resolve]), params + [start, end])


def drill(arm, seed=SEED):
    first_version, resolve = ARMS[arm]
    crm, orders = dataset(seed)
    con = duckdb.connect()
    load(con, crm, orders)
    build_dim(con, LATE_FROM - timedelta(days=1), first_version)
    load_facts(con, resolve, FIRST_ORDER, LATE_FROM)
    build_dim(con, OPEN_END, first_version)
    load_facts(con, resolve, LATE_FROM, OPEN_END)
    outcome = Outcome(arm, *con.execute(MEASURES).fetchone())
    con.close()
    return outcome


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--arm", choices=sorted(ARMS), action="append")
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args(argv)
    print(f"{'arm':16} {'facts':>6} {'known_on_unknown':>17} {'on_inferred':>12} {'orphans':>8} {'stale':>6}")
    clean = True
    for arm in args.arm or list(ARMS):
        o = drill(arm, args.seed)
        print(f"{o.arm:16} {o.facts:>6} {o.known_on_unknown:>17} {o.on_inferred:>12} {o.orphans:>8} {o.stale:>6}")
        clean = clean and o.known_on_unknown == o.orphans == o.stale == 0
    return 0 if clean else 1


if __name__ == "__main__":
    sys.exit(main())
