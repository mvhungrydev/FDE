-- The latest known version of each order: one row per order_id.
with ranked as (
    select
        *,
        row_number() over (
            partition by order_id
            order by updated_at desc, _file_date desc
        ) as version_rank
    from {{ source('raw', 'orders_feed') }}
)
select order_id, customer_id, ordered_at, status, amount, updated_at, _file_date
from ranked
where version_rank = 1
