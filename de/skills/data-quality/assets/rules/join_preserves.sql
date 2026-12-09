select f.fact_rows, j.joined_rows, f.fact_amount, j.joined_amount, 'join_preserves' as rule_id
from (select count(*) as fact_rows, coalesce(sum(s.amount_minor), 0) as fact_amount
      from stg_orders as s where s.load_id = %(load_id)s) as f
cross join (select count(*) as joined_rows, coalesce(sum(s.amount_minor), 0) as joined_amount
            from stg_orders as s
            left join customer_segment as c on c.customer_id = s.customer_id and c.is_current
            where s.load_id = %(load_id)s) as j
where f.fact_rows <> j.joined_rows or f.fact_amount <> j.joined_amount
