select count(*) as batch_rows,
       sum(case when s.country is null then 1 else 0 end) as country_nulls
from stg_orders as s
where s.load_id = %(load_id)s
