select s.row_no, s.status, 'accepted_status' as rule_id
from stg_orders as s
where s.load_id = %(load_id)s
  and (s.status is null or s.status not in ('placed', 'paid', 'shipped', 'refunded'))
