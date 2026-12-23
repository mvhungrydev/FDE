-- 17. How many customers in each state have no email address? Use count(email) and
--     count(*): they differ because count(column) skips NULLs.
-- Columns: state, customers, with_email, missing_email, missing_pct (rounded to 1 place)
-- Order:   missing_pct (worst first), then state

-- Write your query below.
