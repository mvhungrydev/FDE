-- 17. How many customers in each state have no email address? Use count(email) and
--     count(*): they differ because count(column) skips NULLs.
-- Columns: state, customers, with_email, missing_email, missing_pct (rounded to 1 place)
-- Order:   missing_pct (worst first), then state
SELECT state,
       count(*) AS customers,
       count(email) AS with_email,
       count(*) - count(email) AS missing_email,
       round(100.0 * (count(*) - count(email)) / count(*), 1) AS missing_pct
FROM customers
GROUP BY state
ORDER BY missing_pct DESC, state;
