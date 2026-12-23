-- 20. Cohort retention. Put each customer in the cohort of the month of their FIRST order
--     (any status). For cohorts January to June 2025: how many customers, and how many
--     ordered again in the following calendar month?
-- Columns: cohort (date: first day of the month), customers, active_next_month,
--          retention_pct (rounded to 1 place)
-- Order:   cohort
WITH firsts AS (
    SELECT customer_id, date_trunc('month', min(ordered_at))::date AS cohort
    FROM orders
    GROUP BY customer_id
), activity AS (
    SELECT DISTINCT customer_id, date_trunc('month', ordered_at)::date AS month
    FROM orders
)
SELECT f.cohort,
       count(*) AS customers,
       count(a.customer_id) AS active_next_month,
       round(100.0 * count(a.customer_id) / count(*), 1) AS retention_pct
FROM firsts f
LEFT JOIN activity a
       ON a.customer_id = f.customer_id
      AND a.month = (f.cohort + interval '1 month')::date
WHERE f.cohort BETWEEN date '2025-01-01' AND date '2025-06-01'
GROUP BY f.cohort
ORDER BY f.cohort;
