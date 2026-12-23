select
    account_no,
    trim(account_name)                    as account_name,
    lower(trim(billing_email))            as billing_email,
    city
from {{ source('raw', 'accounts') }}
