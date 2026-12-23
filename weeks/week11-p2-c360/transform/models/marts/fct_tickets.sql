select
    t.ticket_id,
    l.crm_id                                            as customer_key,
    l.method                                            as match_method,
    t.requester_email,
    t.subject,
    t.topic,
    t.shipment_id,
    t.status,
    t.priority,
    t.created_at,
    t.updated_at,
    t.status in ('open', 'pending')                     as is_open
from {{ ref('stg_tickets') }} t
left join {{ source('resolved', 'ticket_links') }} l using (ticket_id)
