select order_date, order_id, tenant_id, account_id, segment, amount_cents,
       sum(case when side = 'current' then 1 else -1 end) as surplus
from (
    select 'current' as side, order_date, order_id, tenant_id, account_id, segment, amount_cents from fct_orders
    union all
    select 'rebuild' as side, order_date, order_id, tenant_id, account_id, segment, amount_cents from fct_orders_rebuild
) as sides
group by order_date, order_id, tenant_id, account_id, segment, amount_cents
having sum(case when side = 'current' then 1 else -1 end) <> 0
order by order_date, order_id
