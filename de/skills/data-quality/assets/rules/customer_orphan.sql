select s.row_no, s.customer_id, 'customer_orphan' as rule_id
from stg_orders as s
where s.load_id = %(load_id)s
  and s.customer_id is not null
  and not exists (select 1 from customers as c where c.customer_id = s.customer_id)
