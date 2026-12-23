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
    case
        when s.status = 'cancelled' then false
        when s.delivered_at is not null then s.delivered_at::date > s.promised_date
        else as_of.as_of_date > s.promised_date
    end                                                         as is_late,
    case
        when s.status = 'cancelled' then 0
        else greatest(
            date_diff('day', s.promised_date, coalesce(s.delivered_at::date, as_of.as_of_date)),
            0)
    end                                                         as days_late,
    s.status in ('in_transit', 'exception')                     as is_open,
    as_of.as_of_date
from {{ ref('stg_shipments') }} s
cross join as_of
left join {{ ref('dim_customers') }} d on d.account_no = s.account_no
