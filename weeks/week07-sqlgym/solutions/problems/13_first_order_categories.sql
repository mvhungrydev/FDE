-- 13. Which categories appear in customers' FIRST order (their earliest by ordered_at,
--     any status)? Count distinct customers per category. Use ROW_NUMBER().
-- Columns: category, customers
-- Order:   customers (most first), then category
WITH numbered AS (
    SELECT order_id, customer_id,
           row_number() OVER (PARTITION BY customer_id ORDER BY ordered_at, order_id) AS n
    FROM orders
)
SELECT p.category, count(DISTINCT n.customer_id) AS customers
FROM numbered n
JOIN order_items oi ON oi.order_id = n.order_id
JOIN products p ON p.product_id = oi.product_id
WHERE n.n = 1
GROUP BY p.category
ORDER BY customers DESC, p.category;
