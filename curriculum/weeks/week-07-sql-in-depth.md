# Week 7: SQL in depth

## This week at a glance

Phase 2 starts here. Customer data lives in databases, and the fastest way to understand a customer’s business is to query it yourself, correctly, on day one. This week you get **ShipFast**: a realistic retailer that runs its own deliveries, with 5,000 customers, 30,000 orders, 26,000 shipments, 2,700 support tickets and a million clickstream events, in PostgreSQL 16.

You solve **20 graded SQL problems** (from simple counts up to cohort retention and gaps-and-islands), one **performance problem** (make a query at least 10x faster without changing it), and then query the same data from Python, safely.

| Block | Hours | What |
| --- | --- | --- |
| Learn | 8 | Lessons 1–6 |
| Build | 9 | 21 problems plus the Python module |
| Customer drill | 3 | One role-play and one decomposition case |
| Write | 2 | A metrics note |

**Starter pack:** `week07-sqlgym.zip`, a new `sqlgym` repo. `docker compose up -d` starts Postgres, `uv run python -m sqlgym.load` loads everything in a few seconds, and `uv run pytest -k 07` grades problem 7 against the answer key. Everyone loads exactly the same data, so everyone’s answers match.

**Verified:** every reference query, the grader and the Python tests run against a real PostgreSQL 16 in my sandbox (26 tests passing). The reference index for problem 21 took the query from 29.8 ms to 0.03 ms.

## Lesson 1: The schema, joins and how SQL is evaluated (1.5 hours)

**The point:** most wrong answers come from not knowing the data’s shape, not from SQL syntax. Learn the tables first.

### ShipFast’s tables

| Table | One row is | Joins to |
| --- | --- | --- |
| `customers` | a customer (state, segment, signup date, email that’s sometimes NULL) |  |
| `products` | a product with its list price |  |
| `orders` | an order with a status: placed, shipped, delivered, cancelled or returned | `customers` |
| `order_items` | one product line in an order, with the **price actually paid** | `orders`, `products` |
| `shipments` | at most one per order: carrier, promised date, and `delivered_at` (NULL while in transit) | `orders` |
| `tickets` | a support ticket; `order_id` is NULL for account and billing issues | `customers`, `orders` |
| `events` | one clickstream event (1M rows, no indexes yet) | `customers` (no foreign key) |

Your first move at any customer is the same: for each table, count the rows, check which columns are NULL and how often, and find what makes a row unique. That’s Week 1’s csvprof, done in SQL.

### The joins you need

| Join | Keeps | Typical use |
| --- | --- | --- |
| `JOIN` (inner) | Only rows with a match on both sides | Orders with their customer |
| `LEFT JOIN` | Every left row; NULLs where there’s no match | Customers *and* their orders, if any |
| `WHERE NOT EXISTS (...)` | Left rows with **no** match: an “anti-join” | Customers who never ordered (problem 5) |
| `WHERE EXISTS (...)` | Left rows with at least one match, without duplicating them | Customers with any urgent ticket |

### The order SQL really runs in

You write `SELECT ... FROM ... WHERE ... GROUP BY ... HAVING ... ORDER BY ... LIMIT`. Postgres works through it in this order:

1. `FROM` and `JOIN`s: build the rows
2. `WHERE`: filter rows
3. `GROUP BY`: collapse into groups
4. `HAVING`: filter groups
5. `SELECT`: compute the output columns, including window functions
6. `ORDER BY`, then `LIMIT`

This explains a lot of error messages. You can’t use a `SELECT` alias in `WHERE`, because `WHERE` runs first. You filter on an aggregate in `HAVING`, not `WHERE`. And a window function’s result can’t be filtered in the same query’s `WHERE`, which is why problem 10 needs a CTE.

### Exercise 1.1: profile ShipFast

In `psql`, answer these with one query each: how many orders have no shipment? How many shipments have no `delivered_at`? How many tickets have no `order_id`? What share of customers have no email? Check that the numbers fit together. For example, should every ‘shipped’ order have a shipment row?

- Hint

  `SELECT status, count(*), count(s.shipment_id) FROM orders o LEFT JOIN shipments s USING (order_id) GROUP BY status;` answers two questions at once: `count(column)` only counts non-NULL values.
- What you should find

  Placed and cancelled orders have no shipment, and every shipped, delivered and returned order has exactly one. Shipments without `delivered_at` match the ‘shipped’ (in transit) orders. Around 900 tickets have no order (the billing and account ones). About 3.5% of customers have no email. When the numbers agree like this, you can trust the data more. When they don’t, you’ve found your first question for the customer.

## Lesson 2: Aggregation, the fan-out trap and CTEs (1.5 hours)

**The point:** aggregate at the right grain. The most expensive SQL mistake in business reporting is summing numbers that a join has silently duplicated.

### Aggregation tools

```sql
SELECT carrier,
       count(*)                                               AS deliveries,
       count(*) FILTER (WHERE delivered_at::date > promised_by) AS late
FROM shipments
WHERE delivered_at IS NOT NULL
GROUP BY carrier
HAVING count(*) > 1000;
```

`FILTER (WHERE ...)` counts or sums a subset inside one pass. It’s cleaner than `sum(CASE WHEN ... THEN 1 ELSE 0 END)`, and Postgres-specific (the `CASE` version works everywhere).

### The fan-out trap

When you join a table that has *several* matching rows, every row on the other side is repeated once per match. Then `sum()` counts it several times. A real example from this dataset, for customer 1475:

```sql
-- WRONG: joining tickets repeats every order line once per ticket
SELECT round(sum(oi.quantity * oi.unit_price), 2)
FROM customers c
JOIN orders o USING (customer_id)
JOIN order_items oi USING (order_id)
LEFT JOIN tickets t ON t.customer_id = c.customer_id
WHERE c.customer_id = 1475;          -- 152,480.92

-- RIGHT: the same customer's spend, without the tickets join
-- ...                               -- 38,120.23
```

This customer has 4 tickets, so the wrong query reports exactly 4 times their real spend, with no error and no warning. **The rule:** aggregate each “many” table separately, down to one row per key, in its own CTE or subquery, and only then join the results.

### CTEs: name each step

A `WITH` clause (a common table expression) names an intermediate result so the query reads top to bottom:

```sql
WITH order_values AS (              -- step 1: one row per order
    SELECT o.order_id, o.customer_id, sum(oi.quantity * oi.unit_price) AS value
    FROM orders o JOIN order_items oi USING (order_id)
    WHERE o.status <> 'cancelled'
    GROUP BY o.order_id, o.customer_id
)
SELECT c.segment, round(avg(ov.value), 2) AS avg_order_value   -- step 2: per segment
FROM order_values ov JOIN customers c USING (customer_id)
GROUP BY c.segment;
```

CTEs are also how you avoid fan-out: each CTE settles its own grain before anything gets joined.

### Exercise 2.1: find the fan-out

A colleague’s report says “average spend per customer with a damaged-item ticket” is $13,491.44. Their query joins `customers`, `orders`, `order_items` and `tickets` (filtered to damaged items), then divides `sum(quantity * unit_price)` by `count(DISTINCT customer_id)`. Rewrite it correctly. Is the true number higher or lower?

- Solution

  ```sql
  WITH damaged AS (
      SELECT DISTINCT customer_id FROM tickets WHERE topic = 'damaged item'
  ), spend AS (
      SELECT o.customer_id, sum(oi.quantity * oi.unit_price) AS total
      FROM orders o JOIN order_items oi USING (order_id)
      WHERE o.status <> 'cancelled'
      GROUP BY o.customer_id
  )
  SELECT round(avg(s.total), 2)
  FROM damaged d JOIN spend s USING (customer_id);
  ```

  It’s much lower: $9,706.39 on this dataset. Customers with two or more damaged-item tickets had their whole spend counted twice or more in the numerator, while `count(DISTINCT ...)` counted each of them once in the denominator. The giveaway in any query: `DISTINCT` in the denominator but not the numerator.

## Lesson 3: Window functions (2 hours)

**The point:** aggregates collapse rows into one per group. Window functions compute across related rows while **keeping every row**. Rankings, running totals, previous values, moving averages and streaks are all window functions, and interviewers love them.

### The shape

```sql
function(...) OVER (PARTITION BY <groups> ORDER BY <sequence> <frame>)
```

- `PARTITION BY` restarts the calculation for each group. Leave it out for one window over everything.
- `ORDER BY` sets the sequence inside each partition.
- The **frame** chooses which nearby rows count: `ROWS BETWEEN 6 PRECEDING AND CURRENT ROW` is “this row and the six before it”.

| Function | Gives | Problem |
| --- | --- | --- |
| `row_number()` | 1, 2, 3, ... with no ties | 13: each customer’s first order |
| `rank()` | 1, 2, 2, 4: ties share, then a gap | 10: top 3 per category |
| `dense_rank()` | 1, 2, 2, 3: ties share, no gap |  |
| `lag(x)`, `lead(x)` | The previous or next row’s value | 12: days between orders |
| `sum(x) OVER (ORDER BY day)` | A running total | 11 |
| `avg(x) OVER (... ROWS BETWEEN 6 PRECEDING AND CURRENT ROW)` | A 7-day moving average | 14 |
| `ntile(10)` | Splits rows into 10 equal-sized groups | 15: spend deciles |

### The gaps-and-islands trick

Problem 19 asks for runs of consecutive days. The trick: number the days in order with `row_number()`, then subtract that number from the date. Within a run of consecutive days, both go up by one each step, so the difference stays the same. A gap changes it.

| day | row\_number | day minus row\_number |
| --- | --- | --- |
| Mar 3 | 1 | Mar 2 |
| Mar 4 | 2 | Mar 2 |
| Mar 5 | 3 | Mar 2 |
| Mar 9 | 4 | Mar 5 |
| Mar 10 | 5 | Mar 5 |

Group by that difference, and each group is one run: Mar 3–5 and Mar 9–10.

### Exercise 3.1: rank, dense rank or row number?

Four products have unit sales of 50, 40, 40 and 30. What do `row_number()`, `rank()` and `dense_rank()` give each one, ordered by units descending? Which would you use for “top 3 products”, and what goes wrong with the others?

- Solution

  | Units | row\_number | rank | dense\_rank |
  | --- | --- | --- | --- |
  | 50 | 1 | 1 | 1 |
  | 40 | 2 | 2 | 2 |
  | 40 | 3 | 2 | 2 |
  | 30 | 4 | 4 | 3 |

  For “top 3”: `row_number` arbitrarily drops one of the tied products, and which one can change between runs. `dense_rank <= 3` returns all four, which is more than 3 distinct products. `rank <= 3` keeps both tied products and stops there. That’s usually the honest answer: “there’s a tie for second place”. Whichever you choose, write down why; a customer will ask.

## Lesson 4: Dates, time zones and NULLs (1 hour)

**The point:** “daily revenue” depends on whose day it is, and NULL doesn’t behave like a value. Both cause wrong numbers that look plausible.

### timestamptz and the day boundary

`timestamptz` stores an exact instant in time. What *date* that instant falls on depends on the session’s time zone. 03:30 UTC on 2 March is still 1 March in Dallas. sqlgym runs everything in UTC (the compose file sets it, and the grader connects with `timezone=UTC`). At a customer, ask early: **“which time zone defines a business day?”** Then write it in your notes.

| Tool | Use |
| --- | --- |
| `ordered_at::date` | The calendar date, in the session’s time zone |
| `date_trunc('month', ordered_at)` | The start of the month: perfect for grouping |
| `date '2026-06-30' - ordered_at::date` | Whole days between dates (an integer) |
| `closed_at - opened_at` | An `interval`; `extract(epoch FROM ...)` gives seconds |
| `generate_series(date '2026-05-01', date '2026-05-31', interval '1 day')` | One row per day, including days with no data |

Filtering by a range (`ordered_at >= '2025-01-01' AND ordered_at < '2026-01-01'`) is better than `extract(year FROM ordered_at) = 2025`. It’s exact at the boundaries, and it can use an index (Lesson 5).

### Missing days are missing rows

A count of tickets per day has no row for a day with zero tickets, so a 7-day moving average quietly averages the wrong days. Problem 14 fixes this by generating every day and `LEFT JOIN`ing the data onto it.

### NULL means “unknown”, not zero or empty

- `NULL = NULL` isn’t true; it’s NULL. Use `IS NULL` and `IS DISTINCT FROM`.
- `count(*)` counts rows; `count(email)` skips NULLs (problem 17).
- `coalesce(email, 'no email')` substitutes a value for NULL.
- **The NOT IN trap**, on this very dataset:

```sql
SELECT count(*) FROM orders WHERE order_id NOT IN (SELECT order_id FROM tickets);
-- 0 (!)
SELECT count(*) FROM orders o
WHERE NOT EXISTS (SELECT 1 FROM tickets t WHERE t.order_id = o.order_id);
-- 28,176
```

`tickets.order_id` contains NULLs (the billing tickets). `x NOT IN (..., NULL)` can never be true, because “is x different from an unknown value?” is unknown. So the first query returns nothing, without any error. **Always use `NOT EXISTS` for anti-joins.**

### Exercise 4.1: one day, two answers

Write a query for the number of orders placed on 2025-03-02, first with the session in UTC and then after `SET timezone = 'America/Chicago';`. Why do the numbers differ, and which one should a Dallas-based operations team see?

- Solution

  ```sql
  SELECT count(*) FROM orders WHERE ordered_at::date = date '2025-03-02';
  ```

  In Chicago time, the “day” runs from 06:00 UTC on 2 March to 06:00 UTC on 3 March, so a different set of orders falls inside it. A Dallas team thinks in local days, so their dashboard should use `America/Chicago`. That said, the decision belongs to the customer, and it has to be applied consistently everywhere, including in the warehouse transformations you’ll build in Week 9.

## Lesson 5: EXPLAIN and indexes (1.5 hours)

**The point:** never guess why a query is slow. Ask Postgres for its plan, then give it an index that matches the query’s shape.

### Reading a plan

`EXPLAIN` shows the plan. `EXPLAIN ANALYZE` actually runs the query and adds real timings. Here it is on the raw events table:

```text
Gather  (cost=1000.00..13804.23 rows=199 width=30)
  Workers Planned: 2
  ->  Parallel Seq Scan on events  (cost=0.00..12784.33 rows=83 width=30)
        Filter: (customer_id = 1234)
```

Read it from the most indented line outward. **Seq Scan** means “read every one of the million rows and check each”. `rows=` is the planner’s estimate, and with `ANALYZE` you see actual rows next to it. A big mismatch means the statistics are stale: run `ANALYZE tablename`.

| Plan node | Means |
| --- | --- |
| Seq Scan | Read the whole table. Fine for small tables or most-of-the-table queries |
| Index Scan | Look up matching rows through an index, then fetch them from the table |
| Index Only Scan | Every column needed is in the index, so the table isn’t touched at all |
| Bitmap Heap Scan | Collect matches from an index, then read them in disk order. For medium-sized results |
| Hash Join, Nested Loop, Merge Join | Three ways to join; the planner chooses by size |

### Designing a composite index

A B-tree index on `(a, b, c)` is like a phone book sorted by last name, then first name, then middle name. It helps any query that pins down a *leading* part of it:

1. **Equality columns first** (`customer_id = 1234`, `event_type = 'checkout'`)
2. **Then the range column** (`occurred_at >= ... AND < ...`)
3. Columns the query only *reads* can go at the end, for an index-only scan

An index on `(occurred_at, customer_id)` would be much weaker for problem 21’s query: the range on the first column means scanning a whole quarter’s events before narrowing to one customer.

### Indexes aren’t free

Every insert and update must maintain every index too, and each index takes disk space. At a customer, check with their DBA before adding indexes to a busy production table. Create them with `CREATE INDEX CONCURRENTLY` so writes aren’t blocked while it builds.

### Exercise 5.1: predict, then check

For problem 21’s query, predict which of these indexes gives an index-only scan, which give an index scan, and which Postgres would probably ignore. Then try each (drop the previous one first) and read the plans.

1. `(customer_id)`
2. `(event_type, occurred_at)`
3. `(customer_id, event_type, occurred_at)`
4. `(occurred_at, customer_id, event_type)`

- Solution
  1. **Index or bitmap scan:** it finds the customer’s 200 rows quickly, then filters by type and date. Much faster already.
  2. Probably a **bitmap scan** of all checkouts in the date range (tens of thousands of rows), then a filter by customer. Better than a sequential scan, but far from ideal.
  3. **Index-only scan:** every condition is satisfied in the index, in the right order, and `occurred_at` (the only column read) is in it too. This is the reference answer, taking it from 29.8 ms to 0.03 ms.
  4. Leads with a range. Postgres does use it, as an index-only scan (every column it needs is in the index), but it has to walk every event in the quarter to find this customer’s nine. On my run: 7.9 ms, against 0.24 ms for option 3, 0.9 ms for option 1 and 10.3 ms for option 2.

  The general lesson: column order matters as much as which columns you choose.

## Lesson 6: Postgres from Python (1 hour)

**The point:** in production code, SQL lives inside Python. Two rules: never build SQL by pasting values into strings, and choose the right tool for the job.

### psycopg 3: plain SQL, safely

```python
import psycopg
from psycopg.rows import dict_row

with psycopg.connect(DATABASE_URL) as conn:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT customer_id, name FROM customers WHERE city = %s", (city,))
        rows = cur.fetchall()          # [{'customer_id': 7, 'name': 'Ana Ruiz'}, ...]
```

`%s` is a **parameter**: the value travels to Postgres separately from the SQL text, so it can never become SQL. Compare:

```python
# NEVER: city = "Dallas' OR '1'='1" returns every customer
cur.execute(f"SELECT * FROM customers WHERE city = '{city}'")
```

This is SQL injection, and it’s still one of the most common security holes found in customer code reviews. Security reviewers will search your code for f-strings inside `execute`. Make sure they find none.

### SQLAlchemy Core: SQL built from Python objects

When a query has optional parts (filters a user may or may not pick), building strings gets ugly and risky. SQLAlchemy Core builds the query from objects instead:

```python
query = select(customers.c.customer_id, customers.c.name).where(customers.c.state == "TX")
if segment is not None:
    query = query.where(customers.c.segment == segment)    # still fully parameterised
```

SQLAlchemy also has an **ORM**, which maps tables to Python classes (`session.get(Customer, 7)`). It’s great for applications that create and update records. For analytics and integrations, which is most FDE data work, Core or plain SQL is clearer about what actually runs. P2 uses both, where each fits.

### Exercise 6.1: spot the injection

Which of these are safe?

```python
cur.execute("SELECT * FROM orders WHERE status = %s", (status,))           # a
cur.execute("SELECT * FROM orders WHERE status = '%s'" % status)           # b
cur.execute(f"SELECT * FROM {table} WHERE order_id = %s", (order_id,))     # c
cur.execute("SELECT * FROM orders ORDER BY " + sort_column)                # d
```

- Solution

  **(a)** is safe. **(b)** isn’t: it’s Python’s `%` string formatting, not a parameter, despite looking similar. **(c)** and **(d)** are unsafe if `table` or `sort_column` comes from a user. Parameters can only stand in for *values*, never for table or column names. For those, check the name against an allow-list (`if sort_column not in {"ordered_at", "status"}: raise ...`), or use `psycopg.sql.Identifier`, which quotes it safely.

## Build: 21 problems and a Python module (9 hours)

Work in `psql` (`docker compose exec db psql -U sqlgym`) or any SQL editor until a query looks right, then paste it into its file and grade it with `uv run pytest -k NN`. A failure tells you whether the column names, the row count or a specific row is wrong. The reference queries are in the pack’s `solutions/problems/`. Open one only after a real attempt, and if you do, close it and rewrite the query from memory the next day.

| Stage | Problems | Skills | Time |
| --- | --- | --- | --- |
| 1 | Set-up and Exercise 1.1 | Loading, profiling | 1 hr |
| 2 | 01–06 | Grouping, joins, anti-joins, FILTER | 1.5 hr |
| 3 | 07–09 | CTEs, aggregating at the right grain | 1 hr |
| 4 | 10–15 | Window functions | 2.5 hr |
| 5 | 16–20 | Time, NULLs, correlated subqueries, gaps and islands, cohorts | 2 hr |
| 6 | 21 and `repo.py` | Indexes, psycopg, SQLAlchemy Core | 1.5 hr |

Commit each stage on its own branch, as usual. A tip for the hard ones: build the query one CTE at a time, running each piece on its own and checking its row count, before adding the next.

- Hints for the hardest problems
  - **04:** subtracting two `date`s gives an integer number of days. Subtracting two `timestamptz`s gives an interval.
  - **12:** `lag(ordered_at) OVER (PARTITION BY customer_id ORDER BY ordered_at)` gives the previous order. Turn the interval into days with `extract(epoch FROM gap) / 86400`, and filter to at least 5 orders with `HAVING`.
  - **14:** generate the days starting **6 days before** 1 May, so the first week’s averages are complete, then filter to May at the very end.
  - **16:** `percentile_cont(0.5) WITHIN GROUP (ORDER BY ...)` is the median. For a custom sort order, `array_position(ARRAY['urgent', 'high', 'normal', 'low'], priority)`.
  - **18:** a correlated subquery (a subquery that refers to the outer row) inside the `SELECT` list: `(SELECT min(ordered_at) FROM orders o WHERE o.customer_id = t.customer_id AND o.ordered_at > t.opened_at)`.
  - **19:** Lesson 3’s trick. `day - (row_number() OVER (ORDER BY day))::integer` is the same for every day in a run.
  - **20:** two CTEs: each customer’s first-order month, and every (customer, month) with activity. LEFT JOIN them on “activity month = cohort + 1 month”.

### Stage 6: indexes and Python

Branch: `stage-6-python`. Write your index for problem 21 (`uv run pytest -k speed -s` prints the before and after timings and the new plan). Then fill in `customers_in_city` and `top_customers` in `src/sqlgym/repo.py`. `test_customers_in_city_is_injection_safe` passes a hostile string. Make sure you understand why your version is safe.

- Solution: repo.py

  ```python
  def customers_in_city(conn: psycopg.Connection, city: str) -> list[dict]:
      with conn.cursor(row_factory=dict_row) as cur:
          cur.execute(
              """
              SELECT customer_id, name, segment, signup_date
              FROM customers
              WHERE lower(city) = lower(%s)
              ORDER BY signup_date DESC, customer_id
              """,
              (city,),
          )
          return cur.fetchall()
  
  
  def top_customers(engine, *, limit=10, segment=None, state=None) -> list[dict]:
      customers = Table("customers", metadata, autoload_with=engine)
      orders = Table("orders", metadata, autoload_with=engine)
      items = Table("order_items", metadata, autoload_with=engine)
  
      spend = func.round(func.sum(items.c.quantity * items.c.unit_price), 2).label("total_spend")
      query = (
          select(customers.c.customer_id, customers.c.name, customers.c.segment, spend)
          .join(orders, orders.c.customer_id == customers.c.customer_id)
          .join(items, items.c.order_id == orders.c.order_id)
          .where(orders.c.status != "cancelled")
          .group_by(customers.c.customer_id, customers.c.name, customers.c.segment)
          .order_by(spend.desc(), customers.c.customer_id)
          .limit(limit)
      )
      if segment is not None:
          query = query.where(customers.c.segment == segment)
      if state is not None:
          query = query.where(customers.c.state == state.upper())
  
      with engine.connect() as connection:
          return [dict(row._mapping) for row in connection.execute(query)]
  ```

### Stretch goals

1. Add problem 22 yourself: “customers whose delivered orders were late more than half the time, with at least 3 deliveries”, and write the answer file with your own query. Then get someone (or me) to try to break your question’s wording.
2. Rewrite problem 18 with a `LEFT JOIN LATERAL` instead of a correlated subquery, and compare the plans.
3. Find another slow query on `events` (say, daily active customers for March 2025), and work out whether an index helps, or whether a summary table would be the better fix.

## Customer drill and writing task (5 hours)

### Role-play: “Your number doesn’t match our dashboard” (45 minutes)

**Setup:** Rachel Kim, ShipFast’s finance lead, says your 2025 revenue figure (from problem 7) is 4% higher than the one on her BI dashboard, and she needs to know which one is right before a board meeting tomorrow.

**Your goals:**

1. Don’t defend your number. Find out exactly how hers is defined: which statuses, which date (ordered, shipped or delivered), which time zone, and whether returns are taken out.
2. List the definitional differences that could explain 4%, and agree how to check each one quickly.
3. Agree on one written definition of “revenue” with her, and who owns it.

**To start:** message me “Start Week 7 role-play”.

### Decomposition case: “Why are our support costs rising?” (45 minutes, timed)

ShipFast’s head of support says ticket volume is up and wants to hire three more agents. Using only the tables you know, write out:

1. Clarifying questions: up compared to when? Per order or in total? Which topics?
2. Five SQL questions you’d ask the data first (for example, tickets per 1,000 orders by month; the share of tickets about late delivery, by carrier)
3. What result would make you recommend fixing a carrier problem instead of hiring

Then message me “Review my Week 7 case”.

### Writing: a metrics note (2 hours)

Write `docs/metrics.md` in sqlgym, defining three ShipFast metrics precisely enough that two analysts would get the same number: **revenue**, **late delivery rate** and **repeat customer rate**. For each, give the definition in one plain sentence, the exact SQL, the edge cases decided (cancelled orders? returns? orders in transit? time zone?) and the value on this dataset. Most “the numbers don’t match” problems are disagreements about definitions, not bugs.

## Done when

- [ ] Exercises 1.1 to 6.1 attempted, each before opening its solution
- [ ] All 26 tests pass: 20 problems, the speed test and the Python module tests
- [ ] At least 5 problems rewritten from memory a day later, without looking
- [ ] Problem 21 at least 10x faster (the reference is roughly 1,000x), with a plan you can explain
- [ ] No f-string anywhere near `execute()` in your code
- [ ] Role-play, decomposition case and metrics note done

**Next week:** Week 8 wrangles messy data in Python with pandas, Polars and DuckDB: dates in six formats, duplicate customers and encodings, at a scale where Week 1’s csvprof would struggle.
