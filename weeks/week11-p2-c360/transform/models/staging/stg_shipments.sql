-- Raw is upserted, so one row per shipment already; qualify keeps that true even if a
-- future loader appends instead.
select
    shipment_id, account_no, origin, destination, carrier, status,
    promised_date, created_at, delivered_at, updated_at
from {{ source('raw', 'shipments') }}
qualify row_number() over (partition by shipment_id order by updated_at desc) = 1
