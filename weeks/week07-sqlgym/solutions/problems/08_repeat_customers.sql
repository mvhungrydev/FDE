-- 08. Of the customers who have ordered at all, how many ordered more than once?
--     Count every order, whatever its status.
-- Columns: customers_with_orders, repeat_customers, repeat_pct (rounded to 1 place)
WITH per_customer AS (
    SELECT customer_id, count(*) AS orders
    FROM orders
    GROUP BY customer_id
)
SELECT count(*) AS customers_with_orders,
       count(*) FILTER (WHERE orders >= 2) AS repeat_customers,
       round(100.0 * count(*) FILTER (WHERE orders >= 2) / count(*), 1) AS repeat_pct
FROM per_customer;
