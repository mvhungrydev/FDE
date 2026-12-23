-- A late rate outside 0..1 means a broken join (double counting), not bad luck.
select * from {{ ref('customer_360') }}
where late_rate_90d < 0 or late_rate_90d > 1
