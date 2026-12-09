import argparse
import random
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

import duckdb

SEED = 20261103
ZONE = "Asia/Kolkata"
EXPONENT = {"INR": 2, "USD": 2, "JPY": 0}
PRICE = {"INR": (10000, 999999), "USD": (500, 49999), "JPY": (300, 60000)}
FIRST_ORDER = datetime(2026, 9, 20)
ORDER_SPAN_SECONDS = 52 * 86400
ORDERS = 140
ZONE_GAP_ORDERS = [(9001, datetime(2026, 9, 30, 20, 0), "USD"), (9002, datetime(2026, 10, 31, 19, 30), "JPY")]
CLOSES = [("2026-09-01", datetime(2026, 10, 3, 12, 0)), ("2026-10-01", datetime(2026, 11, 3, 12, 0))]
EDITS = 30
EDIT_FROM = datetime(2026, 10, 25)
EDIT_SPAN_SECONDS = 30 * 86400


@dataclass(frozen=True)
class MonthFigure:
    currency: str
    published_at_close: int
    overwrite_rebuilt: int
    reversal_as_closed: int
    reversal_current: int


@dataclass(frozen=True)
class Drill:
    figures: list
    month_lines: int
    edited_after_close: int
    utc_cut_moves: int


def dataset(seed=SEED):
    rng = random.Random(seed)
    orders, lines = [], []
    spec = [(i, FIRST_ORDER + timedelta(seconds=rng.randrange(ORDER_SPAN_SECONDS)), rng.choice(sorted(EXPONENT))) for i in range(1, ORDERS + 1)]
    for order_id, at, currency in spec + ZONE_GAP_ORDERS:
        orders.append((order_id, at))
        for line_no in range(1, rng.randint(1, 3) + 1):
            lines.append([order_id, line_no, currency, rng.randint(*PRICE[currency])])
    ordered_at = dict(orders)
    editable = [l for l in lines if l[0] < 9000]
    planned = []
    for _ in range(EDITS):
        line = rng.choice(editable)
        at = max(EDIT_FROM + timedelta(seconds=rng.randrange(EDIT_SPAN_SECONDS)), ordered_at[line[0]] + timedelta(hours=1))
        planned.append((at, line, rng.random()))
    mid_october = [l for l in editable if datetime(2026, 10, 5) <= ordered_at[l[0]] < datetime(2026, 10, 25)]
    planned.append((CLOSES[1][1], rng.choice(mid_october), 0.5))
    edits = []
    for edit_id, (at, line, draw) in enumerate(sorted(planned, key=lambda p: p[0]), start=1):
        new = 0 if draw < 0.2 else max(1, int(line[3] * (0.6 + 0.7 * draw)))
        edits.append((edit_id, line[0], line[1], at, line[3], new))
        line[3] = new
    return orders, [tuple(l) for l in lines], edits


def money_text(minor, currency):
    return str(Decimal(minor).scaleb(-EXPONENT[currency]))


SOURCE = [
    "create table orders (order_id integer, ordered_at timestamp)",
    "create table order_lines (order_id integer, line_no integer, currency varchar, amount varchar)",
    "create table line_edits (edit_id integer, order_id integer, line_no integer, edited_at timestamp, old_amount varchar, new_amount varchar)",
    "create table close_calendar (month date, closed_at timestamp)",
    "create table currency (code varchar, exponent integer)",
]

MINOR = "cast(cast({col} as decimal(18, 3)) * cast(pow(10, c.exponent) as integer) as bigint)"
BUSINESS_DAY = f"cast(timezone('{ZONE}', timezone('UTC', o.ordered_at)) as date)"

MODEL = f"""
create table line_month as
select l.order_id, l.line_no, l.currency, c.exponent, date_trunc('month', {BUSINESS_DAY}) as business_month,
       o.ordered_at, {MINOR.format(col='l.amount')} as current_minor
from order_lines as l
join orders as o using (order_id)
join currency as c on c.code = l.currency;

create table fct_revenue_entry (
    order_id integer not null, line_no integer not null, edit_id integer not null, kind varchar not null,
    currency varchar not null, business_month date not null, recorded_at timestamp not null, amount_minor bigint not null,
    primary key (order_id, line_no, edit_id, kind)
);

insert into fct_revenue_entry
with first_edit as (
    select order_id, line_no, old_amount,
           row_number() over (partition by order_id, line_no order by edited_at, edit_id) as seq
    from line_edits
)
select m.order_id, m.line_no, 0, 'book', m.currency, m.business_month, m.ordered_at,
       coalesce({MINOR.format(col='f.old_amount')}, m.current_minor)
from line_month as m
join currency as c on c.code = m.currency
left join first_edit as f on f.order_id = m.order_id and f.line_no = m.line_no and f.seq = 1
union all
select m.order_id, m.line_no, e.edit_id, 'reverse', m.currency, m.business_month, e.edited_at, -{MINOR.format(col='e.old_amount')}
from line_edits as e
join line_month as m using (order_id, line_no)
join currency as c on c.code = m.currency
union all
select m.order_id, m.line_no, e.edit_id, 'rebook', m.currency, m.business_month, e.edited_at, {MINOR.format(col='e.new_amount')}
from line_edits as e
join line_month as m using (order_id, line_no)
join currency as c on c.code = m.currency;
"""
OVERWRITE = "select currency, sum(current_minor) from line_month where business_month = ? group by currency"
AS_CLOSED = """
select e.currency, sum(e.amount_minor)
from fct_revenue_entry as e
join close_calendar as k on k.month = e.business_month
where e.business_month = ? and e.recorded_at <= k.closed_at
group by e.currency
"""
CURRENT = "select currency, sum(amount_minor) from fct_revenue_entry where business_month = ? group by currency"
EDITED_AFTER_CLOSE = """
select count(*), count(*) filter (where exists (
    select 1 from line_edits as e join close_calendar as k on k.month = m.business_month
    where e.order_id = m.order_id and e.line_no = m.line_no and e.edited_at > k.closed_at))
from line_month as m where m.business_month = ?
"""
UTC_CUT_MOVES = "select count(*) from line_month where date_trunc('month', ordered_at) <> business_month"


def source(con, orders, lines, edits, through=None):
    for ddl in SOURCE:
        con.execute(ddl)
    kept = [e for e in edits if through is None or e[3] <= through]
    state = {(l[0], l[1]): l[3] for l in lines}
    for e in reversed(edits):
        if e not in kept:
            state[(e[1], e[2])] = e[4]
    con.executemany("insert into orders values (?, ?)", orders)
    con.executemany("insert into order_lines values (?, ?, ?, ?)", [(o, n, c, money_text(state[(o, n)], c)) for o, n, c, _ in lines])
    currency_of = {(l[0], l[1]): l[2] for l in lines}
    edit_rows = [(i, o, n, at, money_text(old, currency_of[(o, n)]), money_text(new, currency_of[(o, n)])) for i, o, n, at, old, new in kept]
    if edit_rows:
        con.executemany("insert into line_edits values (?, ?, ?, ?, ?, ?)", edit_rows)
    con.executemany("insert into close_calendar values (?, ?)", CLOSES)
    con.executemany("insert into currency values (?, ?)", list(EXPONENT.items()))
    con.execute(MODEL)


def by_currency(con, sql, month):
    return dict(con.execute(sql, [month]).fetchall())


def drill(month="2026-10-01", seed=SEED):
    orders, lines, edits = dataset(seed)
    closed_at = dict(CLOSES)[month]
    at_close = duckdb.connect()
    source(at_close, orders, lines, edits, through=closed_at)
    published = by_currency(at_close, OVERWRITE, month)
    at_close.close()
    con = duckdb.connect()
    source(con, orders, lines, edits)
    rebuilt, as_closed, current = (by_currency(con, sql, month) for sql in (OVERWRITE, AS_CLOSED, CURRENT))
    total, after = con.execute(EDITED_AFTER_CLOSE, [month]).fetchone()
    moves = con.execute(UTC_CUT_MOVES).fetchone()[0]
    con.close()
    figures = [MonthFigure(c, published[c], rebuilt[c], as_closed[c], current[c]) for c in sorted(published)]
    return Drill(figures, total, after, moves)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--month", default="2026-10-01")
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args(argv)
    d = drill(args.month, args.seed)
    print(f"{'currency':8} {'published_at_close':>19} {'overwrite_rebuilt':>18} {'reversal_as_closed':>19} {'reversal_current':>17}")
    for f in d.figures:
        print(f"{f.currency:8} {f.published_at_close:>19} {f.overwrite_rebuilt:>18} {f.reversal_as_closed:>19} {f.reversal_current:>17}")
    print(f"lines in month {d.month_lines}, edited after close {d.edited_after_close}, lines a UTC cut puts in another month {d.utc_cut_moves}")
    kept = all(f.reversal_as_closed == f.published_at_close and f.reversal_current == f.overwrite_rebuilt for f in d.figures)
    return 0 if kept else 1


if __name__ == "__main__":
    sys.exit(main())
