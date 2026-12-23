select customer_id, name, state, segment
from {{ source('raw', 'customers') }}
