select
    c.customer_id,
    c.name,
    c.state,
    c.segment,
    count(o.order_id) as orders,
    coalesce(sum(o.amount) filter (where o.counts_as_revenue), 0) as lifetime_revenue,
    min(o.ordered_at) as first_order_at
from {{ ref('stg_customers') }} as c
left join {{ ref('fct_orders') }} as o using (customer_id)
group by all
