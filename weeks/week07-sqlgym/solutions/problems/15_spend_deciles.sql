-- 15. Split customers who have spent anything (orders that weren't cancelled) into 10
--     equal groups by total spend, with NTILE(10). Decile 1 is the biggest spenders.
-- Columns: decile, customers, min_spend, max_spend (spend rounded to 2 places)
-- Order:   decile
WITH spend AS (
    SELECT o.customer_id, sum(oi.quantity * oi.unit_price) AS total
    FROM orders o
    JOIN order_items oi ON oi.order_id = o.order_id
    WHERE o.status <> 'cancelled'
    GROUP BY o.customer_id
), tiled AS (
    SELECT customer_id, total, ntile(10) OVER (ORDER BY total DESC, customer_id) AS decile
    FROM spend
)
SELECT decile, count(*) AS customers, round(min(total), 2) AS min_spend, round(max(total), 2) AS max_spend
FROM tiled
GROUP BY decile
ORDER BY decile;
