with as_of as (
    select max(created_at)::date as as_of_date from {{ ref('stg_shipments') }}
)

select
    s.shipment_id,
    d.customer_key,
    s.account_no,
    s.origin,
    s.destination,
    s.carrier,
    s.status,
    s.promised_date,
    s.created_at,
    s.delivered_at,
    -- late: delivered after the promised date, or not delivered (and not cancelled)
    -- once the promised date has passed. days_late: how many days past it, never < 0.
    -- TODO 6: compute is_late and days_late as described above
    false                                                       as is_late,
    0                                                           as days_late,
    s.status in ('in_transit', 'exception')                     as is_open,
    as_of.as_of_date
from {{ ref('stg_shipments') }} s
cross join as_of
left join {{ ref('dim_customers') }} d on d.account_no = s.account_no
