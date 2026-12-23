-- One row per real-world customer. A CRM customer and the billing account entity
-- resolution matched to it become ONE row; accounts nobody matched stand alone.
with crm as (
    select c.*, l.account_no, l.score as match_score
    from {{ ref('stg_crm_customers') }} c
    left join {{ source('resolved', 'customer_links') }} l using (crm_id)
),

billing_only as (
    select a.*
    from {{ ref('stg_accounts') }} a
    where a.account_no not in (select account_no from {{ source('resolved', 'customer_links') }})
)

select
    crm_id                                      as customer_key,
    crm_id,
    account_no,
    company_name                                as name,
    contact_email,
    city,
    tier,
    match_score,
    'crm'                                       as source
from crm

union all

select
    account_no                                  as customer_key,
    null                                        as crm_id,
    account_no,
    account_name                                as name,
    billing_email                               as contact_email,
    city,
    null                                        as tier,
    null                                        as match_score,
    'billing_only'                              as source
from billing_only
