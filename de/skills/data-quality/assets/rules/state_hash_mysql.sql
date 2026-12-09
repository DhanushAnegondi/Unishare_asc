select count(*) as row_count,
       coalesce(sum(cast(conv(left(sha2(r.row_text, 256), 15), 16, 10) as unsigned)), 0) as state_hash
from (select json_array(o.order_id, o.customer_id, o.status, o.currency, o.amount_minor, o.country,
                        cast(o.ordered_at as char)) as row_text
      from orders as o
      where o.business_date = %(business_date)s) as r
