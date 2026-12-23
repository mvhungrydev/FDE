-- The one row an operations lead looks at first.
with ship as (
    select
        customer_key,
        count(*) filter (where created_at::date > as_of_date - 90)                 as shipments_90d,
        count(*) filter (where created_at::date > as_of_date - 90 and is_late)     as late_90d,
        count(*) filter (where is_open)                                             as open_shipments,
        max(created_at)                                                             as last_shipment_at
    from {{ ref('fct_shipments') }}
    group by 1
),

tix as (
    select
        customer_key,
        count(*) filter (where is_open)  as open_tickets,
        count(*)                         as tickets_total,
        max(created_at)                  as last_ticket_at
    from {{ ref('fct_tickets') }}
    where customer_key is not null
    group by 1
)

select
    d.customer_key,
    d.name,
    d.tier,
    d.city,
    d.source,
    coalesce(s.shipments_90d, 0)                                        as shipments_90d,
    coalesce(s.late_90d, 0)                                             as late_90d,
    round(coalesce(s.late_90d, 0) / nullif(s.shipments_90d, 0), 3)      as late_rate_90d,
    coalesce(s.open_shipments, 0)                                       as open_shipments,
    coalesce(t.open_tickets, 0)                                         as open_tickets,
    coalesce(t.tickets_total, 0)                                        as tickets_total,
    s.last_shipment_at,
    t.last_ticket_at
from {{ ref('dim_customers') }} d
left join ship s using (customer_key)
left join tix t using (customer_key)
