-- A singular test: it fails if this query returns any rows.
select order_id, amount
from {{ ref('fct_orders') }}
where amount <= 0
