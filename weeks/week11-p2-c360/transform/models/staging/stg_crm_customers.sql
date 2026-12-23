select
    crm_id,
    trim(company)                         as company_name,
    lower(trim(contact_email))            as contact_email,
    city,
    tier,
    updated_at
from {{ source('raw', 'crm_customers') }}
