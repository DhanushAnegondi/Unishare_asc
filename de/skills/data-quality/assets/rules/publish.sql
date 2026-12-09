delete from orders
where business_date = %(business_date)s
   or order_id in (select s.order_id
                   from stg_orders as s
                   where s.load_id = %(load_id)s
                     and not exists (select 1 from rejects as r where r.load_id = s.load_id and r.row_no = s.row_no));

insert into orders (load_id, order_id, customer_id, status, currency, amount_minor, country, ordered_at, business_date)
select s.load_id, s.order_id, s.customer_id, s.status, s.currency, s.amount_minor, s.country, s.ordered_at, %(business_date)s
from stg_orders as s
where s.load_id = %(load_id)s
  and not exists (select 1 from rejects as r where r.load_id = s.load_id and r.row_no = s.row_no);
