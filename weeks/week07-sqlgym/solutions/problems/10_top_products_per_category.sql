-- 10. The top 3 products in each category by units sold (all orders except cancelled).
--     Use RANK(), so ties share a rank and can produce more than 3 rows.
-- Columns: category, product_id, units, rank
-- Order:   category, rank, product_id
WITH units AS (
    SELECT p.category, p.product_id, sum(oi.quantity) AS units
    FROM order_items oi
    JOIN orders o ON o.order_id = oi.order_id
    JOIN products p ON p.product_id = oi.product_id
    WHERE o.status <> 'cancelled'
    GROUP BY p.category, p.product_id
), ranked AS (
    SELECT category, product_id, units,
           rank() OVER (PARTITION BY category ORDER BY units DESC) AS rank
    FROM units
)
SELECT category, product_id, units, rank
FROM ranked
WHERE rank <= 3
ORDER BY category, rank, product_id;
