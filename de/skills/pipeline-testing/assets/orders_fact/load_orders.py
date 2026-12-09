import re
from datetime import date, datetime, time, timedelta

DELETE_DAY = "delete from fct_orders where order_date = %(day)s"

INSERT_DAY = """
insert into fct_orders (order_id, tenant_id, account_id, segment, amount_cents, order_date)
select r.order_id, r.tenant_id, r.account_id, coalesce(s.segment, 'unknown'), r.amount_cents, %(day)s
from (
    select e.order_id, e.tenant_id, e.account_id, e.amount_cents, e.event_ts, e.op,
           row_number() over (partition by e.order_id order by e.updated_at desc, e.ingest_seq desc) as rn
    from stg_order_events e
    where e.event_ts >= %(lo)s and e.event_ts < %(hi)s
) r
join accounts a on a.account_id = r.account_id and a.tenant_id = r.tenant_id
left join customer_segments s
    on s.tenant_id = r.tenant_id and s.account_id = r.account_id and s.valid_from <= r.event_ts and r.event_ts < s.valid_to
where r.rn = 1 and r.op <> 'D'
"""


def bounds(day: date) -> dict[str, object]:
    lo = datetime.combine(day, time())
    return {"day": day, "lo": lo, "hi": lo + timedelta(days=1)}


def qmark(sql: str) -> str:
    return re.sub(r"%\((\w+)\)s", r":\1", sql)


def load_day(conn, day: date, paramstyle: str = "pyformat") -> None:
    params = bounds(day)
    statements = [DELETE_DAY, INSERT_DAY] if paramstyle == "pyformat" else [qmark(DELETE_DAY), qmark(INSERT_DAY)]
    cursor = conn.cursor()
    try:
        for sql in statements:
            cursor.execute(sql, params)
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        cursor.close()
