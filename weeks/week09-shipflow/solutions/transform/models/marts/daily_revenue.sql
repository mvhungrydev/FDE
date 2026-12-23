select
    order_date,
    count(*) as orders,
    count(*) filter (where counts_as_revenue) as revenue_orders,
    sum(amount) filter (where counts_as_revenue) as revenue
from {{ ref('fct_orders') }}
group by order_date
order by order_date
