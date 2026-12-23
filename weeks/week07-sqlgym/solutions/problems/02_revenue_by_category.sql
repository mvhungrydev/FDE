-- 02. Revenue by product category, counting only orders that are shipped or delivered.
--     Revenue of a line = quantity * the order_items unit_price (the price paid).
-- Columns: category, revenue (rounded to 2 places)
-- Order:   revenue (highest first)
SELECT p.category, round(sum(oi.quantity * oi.unit_price), 2) AS revenue
FROM order_items oi
JOIN orders o ON o.order_id = oi.order_id
JOIN products p ON p.product_id = oi.product_id
WHERE o.status IN ('shipped', 'delivered')
GROUP BY p.category
ORDER BY revenue DESC;
