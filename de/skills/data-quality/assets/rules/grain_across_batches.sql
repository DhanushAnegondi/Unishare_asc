select o.order_id, count(*) as copies, 'grain_across_batches' as rule_id
from orders as o
where o.order_id in (select s.order_id from stg_orders as s where s.load_id = %(load_id)s)
group by o.order_id
having count(*) > 1
