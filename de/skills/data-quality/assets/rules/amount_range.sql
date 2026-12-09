select s.row_no, s.amount_minor, 'amount_range' as rule_id
from stg_orders as s
where s.load_id = %(load_id)s
  and (s.amount_minor < 0 or s.amount_minor > %(max_amount_minor)s)
