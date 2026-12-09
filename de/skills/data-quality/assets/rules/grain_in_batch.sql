select s.order_id, count(*) as copies, 'grain_in_batch' as rule_id
from stg_orders as s
where s.load_id = %(load_id)s
group by s.order_id
having count(*) > 1
