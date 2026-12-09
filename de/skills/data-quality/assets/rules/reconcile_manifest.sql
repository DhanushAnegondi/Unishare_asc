select k.currency, coalesce(m.row_count, 0) as row_count, coalesce(p.n, 0) + coalesce(r.n, 0) as accounted_rows,
       coalesce(m.amount_minor, 0) as amount_minor, coalesce(p.amount, 0) + coalesce(r.amount, 0) as accounted_amount,
       'reconcile_manifest' as rule_id
from (select currency from extract_manifest where load_id = %(load_id)s
      union select currency from orders where load_id = %(load_id)s
      union select currency from stg_orders where load_id = %(load_id)s) as k
left join extract_manifest as m on m.load_id = %(load_id)s and m.currency = k.currency
left join (select o.currency, count(*) as n, sum(o.amount_minor) as amount
           from orders as o where o.load_id = %(load_id)s group by o.currency) as p
       on p.currency = k.currency
left join (select s.currency, count(*) as n, sum(coalesce(s.amount_minor, 0)) as amount
           from stg_orders as s
           where s.load_id = %(load_id)s
             and exists (select 1 from rejects as j where j.load_id = s.load_id and j.row_no = s.row_no)
           group by s.currency) as r
       on r.currency = k.currency
where coalesce(m.row_count, 0) <> coalesce(p.n, 0) + coalesce(r.n, 0)
   or coalesce(m.amount_minor, 0) <> coalesce(p.amount, 0) + coalesce(r.amount, 0)
