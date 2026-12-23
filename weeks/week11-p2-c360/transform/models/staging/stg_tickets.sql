select
    ticket_id, lower(trim(requester_email)) as requester_email, subject, topic,
    shipment_id, status, priority, created_at, updated_at
from {{ source('raw', 'tickets') }}
qualify row_number() over (partition by ticket_id order by updated_at desc) = 1
