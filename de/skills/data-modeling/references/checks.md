# Model checks

One text per check runs on Postgres and MySQL 8.4 through psycopg2 or PyMySQL (`%(name)s` parameters).
Every check except the two series returns violating rows, first column the key; zero rows is a pass.
Tables: `crm_snapshot`, `dim_customer` (half-open `[valid_from, valid_to)`, open end `%(open_end)s` =
`9999-12-31 00:00:00`, `is_inferred`, `inferred_on`, `is_deleted`), `fct_order` (grain `order_id, line_no`, stored
`customer_key`, `load_date`), `fct_revenue_entry` (grain `order_id, line_no, edit_id, kind`: the booking row has edit 0,
each edit adds a reversal and a rebook, all with `recorded_at`), `close_calendar`, `revenue_close` (the figure
published at each close). `tests/de/test_data_modeling.py` runs each on a clean
fixture and on one planted violation per check.

### source_grain

Run on the source before any model SQL (rule 1).

```sql
select customer_id, snapshot_at, count(*) as copies
from crm_snapshot
group by customer_id, snapshot_at
having count(*) > 1
```

### fact_grain

One branch per model table, each on its own key (rule 1).

```sql
select order_id, line_no, count(*) as copies, 'fct_order' as model
from fct_order
group by order_id, line_no
having count(*) > 1
union all
select order_id, line_no, count(*), 'fct_revenue_entry'
from fct_revenue_entry
group by order_id, line_no, edit_id, kind
having count(*) > 1
```

### history_ranges

Overlap, gap and empty range per key, and the open-row count: one open row per key, none when the last row was
closed by a delete. A gap is legal only after a delete marker.

```sql
with ordered as (
    select customer_id, valid_from, valid_to, is_deleted,
           lead(valid_from) over (partition by customer_id order by valid_from) as next_from
    from dim_customer
)
select customer_id, valid_from, 'empty range' as problem from ordered where valid_to <= valid_from
union all
select customer_id, valid_from, 'overlaps next' from ordered where next_from < valid_to
union all
select customer_id, valid_from, 'gap before next' from ordered where next_from > valid_to and not is_deleted
union all
select customer_id, max(valid_from), 'open rows' from ordered
group by customer_id
having sum(case when valid_to = %(open_end)s then 1 else 0 end)
    <> max(case when next_from is null and not is_deleted then 1 else 0 end)
```

On Postgres the overlap is also refused at write time (MySQL has no equivalent; the query is the guard there):

```sql
create extension if not exists btree_gist;
alter table dim_customer add constraint dim_customer_no_overlap
    exclude using gist (customer_id with =, tsrange(valid_from, valid_to) with &&);
```

### stale_key

A stored version key whose range no longer covers the event: resolved on the current-row flag, or a backdated
correction moved the range after load (rules 4, 7).

```sql
select f.order_id, f.line_no, f.customer_key
from fct_order as f
join dim_customer as d on d.customer_key = f.customer_key
where not (f.order_at >= d.valid_from and f.order_at < d.valid_to)
```

### orphan_key

After every dimension rebuild; an inferred key the rebuilt dimension no longer produces shows here (rule 6).

```sql
select f.order_id, f.line_no, f.customer_key
from fct_order as f
where not exists (select 1 from dim_customer as d where d.customer_key = f.customer_key)
```

### unknown_share

Series, one row per load date. Alert on a change against the previous loads, not on a fixed share (rule 5).

```sql
select f.load_date, count(*) as fact_rows,
       sum(case when d.customer_id < 0 then 1 else 0 end) as on_unknown,
       sum(case when d.is_inferred then 1 else 0 end) as on_inferred
from fct_order as f
join dim_customer as d on d.customer_key = f.customer_key
group by f.load_date
order by f.load_date
```

### inferred_age

The caller passes `%(stale_before)s` as a date; no date arithmetic in the text, so both engines read it alike.

```sql
select customer_id, inferred_on
from dim_customer
where is_inferred and inferred_on < %(stale_before)s
```

### closed_period_drift

The published close figure against the entries recorded by the close (rule 2). `revenue_close` is written once at each
close and never rebuilt: compared with a figure the same build computed from the same entries, this check is empty by
construction.

```sql
select p.month, p.currency, p.amount_minor as published, coalesce(sum(e.amount_minor), 0) as as_closed
from revenue_close as p
join close_calendar as k on k.month = p.month
left join fct_revenue_entry as e
    on e.business_month = p.month and e.currency = p.currency and e.recorded_at <= k.closed_at
group by p.month, p.currency, p.amount_minor
having coalesce(sum(e.amount_minor), 0) <> p.amount_minor
```

### float_money

Every floating column in the schema; a column the contract lists as floating is excluded by the caller.

```sql
select table_name, column_name, data_type
from information_schema.columns
where table_schema = %(schema)s
  and data_type in ('real', 'double precision', 'float', 'double')
```

### versions_per_key

Series for rule 13: the top of the distribution after the first month of history.

```sql
select customer_id, count(*) as versions
from dim_customer
group by customer_id
order by versions desc, customer_id
limit 20
```
