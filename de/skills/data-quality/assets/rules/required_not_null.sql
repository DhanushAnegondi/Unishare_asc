select s.row_no, s.order_id, 'required_not_null' as rule_id
from stg_orders as s
where s.load_id = %(load_id)s
  and (s.order_id is null or s.customer_id is null or s.status is null or s.currency is null
       or s.amount_minor is null or s.ordered_at is null)
