-- One row per order, built INCREMENTALLY: each run only reprocesses orders that
-- changed in files newer than the newest file already in this table.
{{
    config(
        materialized='incremental',
        unique_key='order_id',
        incremental_strategy='delete+insert'
    )
}}

with changed as (
    select * from {{ ref('stg_orders') }}
    {% if is_incremental() %}
    where order_id in (
        select order_id from {{ source('raw', 'orders_feed') }}
        where _file_date > (select coalesce(max(_file_date), date '1900-01-01') from {{ this }})
    )
    {% endif %}
)
select
    order_id,
    customer_id,
    ordered_at,
    cast(ordered_at as date) as order_date,
    status,
    amount,
    status not in ('cancelled', 'returned') as counts_as_revenue,
    updated_at,
    _file_date
from changed
