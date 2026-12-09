select count(*) as row_count,
       coalesce(sum(('x' || left(md5(r.row_text), 16))::bit(64)::bigint), 0) as state_hash
from (select row(o.order_id, o.customer_id, o.status, o.currency, o.amount_minor, o.country,
                 to_char(o.ordered_at, 'YYYY-MM-DD"T"HH24:MI:SS.US'))::text as row_text
      from orders as o
      where o.business_date = %(business_date)s) as r
