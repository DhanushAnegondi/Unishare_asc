select count(*) as batch_rows,
       sum(case when j.row_no is not null then 1 else 0 end) as rejected_rows,
       coalesce(sum(abs(s.amount_minor)), 0) as batch_amount,
       coalesce(sum(case when j.row_no is not null then abs(s.amount_minor) else 0 end), 0) as rejected_amount
from stg_orders as s
left join (select distinct load_id, row_no from rejects) as j on j.load_id = s.load_id and j.row_no = s.row_no
where s.load_id = %(load_id)s
