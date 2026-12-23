# Flagship B — Ask the City

**Domain:** public sector open data · **Headline skill:** text-to-SQL you can prove is correct · **About 70 hours** · **Start after:** Phase 3

## The customer and the problem

A city’s performance office publishes dozens of datasets on its open data portal, and still gets hundreds of questions a month from residents, council staff and reporters: “How long do pothole repairs take in my area?” “How many permits were issued in Pilsen last year?” Each one takes an analyst an hour. They want a desk that answers in plain English or Spanish. Their condition is blunt: **one wrong number in a newspaper and the project is cancelled.**

So the product is not “a chatbot over a database”. It is a system where every answer shows the query and rows behind it, every metric is defined once and reviewed, the model never does arithmetic, and the desk says “the data can’t answer that” rather than guess.

**Starter pack:** `flagship-b-askcity.zip` (sent in our chat). Five TODOs; the starter shows **17 failed, 3 passed**. The data is synthetic, shaped like a city’s 311 and permit exports, so the tests are exact; Milestone 1 swaps in the real portal.

---

## Milestones

| # | Milestone | Hours | You can show |
| --- | --- | --- | --- |
| 1 | **Real data.** Pull three datasets (311 requests, building permits, budget lines) from a Socrata portal (Chicago and New York both run one) with the SODA API, using `$select`, `$where`, `$limit` and `$offset` to page, and an app token in the `X-App-Token` header. Load into DuckDB nightly. | 8 | a refresh job and row counts that match the portal |
| 2 | **Semantic layer.** TODO 1. Define 10–15 metrics with the performance office’s analysts, each with a written description they sign off. | 8 | `semantic.yaml` reviewed by a “customer” |
| 3 | **Safety.** TODO 2, plus the engine lockdown (Lesson 2). | 5 | the attack table in Lesson 2, all refused |
| 4 | **The agent.** TODO 3, then Claude with one forced tool (`query_metric`, generated from the layer by `tool_schema`) and a second, optional explore mode with guarded raw SQL. | 10 | ten questions answered with SQL, rows and a definition |
| 5 | **Evals.** TODOs 4–5. Grow the golden set to 150 questions (100 English, 50 Spanish), each with a hand-written reference query, including 30 that must be refused. | 14 | an eval report: numbers right, refusals right, both kinds of refusal error |
| 6 | **UI.** Answer, chart, the SQL (collapsed), the rows (as an accessible table), the metric definition, and “Report a wrong answer”. English and Spanish. WCAG 2.2 AA: keyboard use, contrast, a text alternative for every chart. | 12 | an accessibility check with zero serious issues |
| 7 | **Ship it** (below) and record a 5-minute demo. | 10 | a public URL and the video |

---

## Lesson 1 — Why a semantic layer

Let a model write SQL freely and it will, sooner or later, compute “average repair time” three different ways in one afternoon: mean or median, including open requests or not, by created date or closed date. Each is defensible; together they make the desk useless, because the numbers disagree.

A semantic layer fixes that: each metric (`median_days_to_close`) has one expression, one table, one filter and one plain-English description, written once and reviewed by the people who own the numbers. The model chooses **which** metric, dimensions, filters and dates; code turns that into SQL. Three rules in `Layer.compile`:

- **values are parameters, never text**: a filter value like `Pothole'; DROP TABLE x;--` is bound with `?` and simply matches nothing
- **only declared dimensions**: “potholes by street” is refused with the list of dimensions that do exist, because the layer has no street
- **a limit always**

The metric description goes into the answer and into the tool definition the model sees, so definition, documentation and behaviour can’t drift apart.

## Lesson 2 — Guarding SQL you didn’t write

Explore mode lets the agent write SQL for questions no metric covers. `guard.check` parses it with sqlglot instead of matching text, and allows exactly one SELECT (CTEs included) over allowed tables, with a row limit added or lowered.

The guard is not enough on its own, and the starter proves it. DuckDB can read files through functions, and no list of forbidden function names will ever be complete. So `db.connect` loads the data and then turns external access off and locks the configuration:

```sql
SET enable_external_access = false;
SET lock_configuration = true;
```

The test `test_the_engine_stops_what_a_guard_bug_lets_through` runs a file read straight against the engine, as if the guard had a bug, and gets a permission error. Two independent layers, each tested, is the answer to give a public-sector security reviewer.

| Attack | Stopped by |
| --- | --- |
| `DROP TABLE requests` / `UPDATE ...` / `COPY ... TO` | guard: only SELECT |
| `SELECT 1; DELETE FROM requests` | guard: one statement |
| `SELECT * FROM read_csv('/etc/passwd')` | guard (table function) and engine |
| `SELECT * FROM 'data/requests.csv'` | guard (not an allowed table) and engine |
| `SET enable_external_access = true` | engine: configuration locked |
| a filter value containing SQL | semantic layer: bound parameter |

## Lesson 3 — Proving the numbers

Every golden question has a **reference query written by hand without the semantic layer**. If the desk’s answer and the reference agree, two independent routes reached the same number. Where they disagree, one of them is wrong, and finding out which is the most valuable hour of the week.

The starter shows this on purpose: the layer computes median repair time with `median(date_diff(...))`, the reference with `quantile_cont(closed_date - created_date, 0.5)`, and they must agree. `same_rows` compares result sets as multisets (row order doesn’t matter, duplicates do), with floats rounded to two places.

`score` counts six numbers, because two different mistakes hide inside “refusals”: refusing a question it should answer (annoying) and answering one it should refuse (dangerous: that is the made-up number in the newspaper). Report both, separately, always.

---

## Ship it

- **AWS:** the API on App Runner or Lambda, Bedrock for the model, DuckDB built nightly by a scheduled job and stored in S3, CloudFront in front of the UI. Reuse Week 25’s traces and cost per question.
- **Self-hosted:** `docker compose` with the API, the UI and a local model through Ollama. Run the golden set against the local model too, and publish both scores: a city that cannot send data to a cloud model will ask.

---

## Role-play — the city’s chief data officer

Say **“Start Flagship B role-play”**. I play the city’s chief data officer, with a press officer and a council aide on the call. Expect: “A reporter got a different number from the portal than from your desk. Which is right?” “Can it answer questions about crime?” (it has no crime data) “What does it do when someone asks it something political?” “Who approves a new metric?”

## Decomposition case — the wrong number

Two months after launch, a council member quotes the desk in a meeting: “pothole repairs take 14 days in my ward”. The public works department says it is 9. Both are using the city’s data. Work out every way both could be right (different definitions, dates, filters, refresh times), how you would find out which happened, what you change so it cannot happen silently again, and what you say publicly. Say **“Review my Flagship B case”** and paste it.

## Writing task — the metric definitions page

Write the public page that defines every metric the desk uses, for residents and reporters: name, plain-English definition, what is included and excluded, refresh time, and the source dataset. Then have the desk link to it from every answer.

---

## Done when

- [ ] Starter TODOs 1–5 pass: **20 passed**; `askcity eval` shows 6/6 and 3/3
- [ ] Three real datasets refreshed nightly from a Socrata portal
- [ ] A reviewed semantic layer of 10–15 metrics, with a public definitions page
- [ ] A golden set of 150 questions (50 in Spanish, 30 to refuse) with hand-written reference queries; zero answers given where a refusal was expected
- [ ] A UI that shows the SQL, rows, chart and definition, meeting WCAG 2.2 AA
- [ ] Deployed on AWS and self-hosted, with the golden set scored on both models
- [ ] Role-play, case and definitions page done; a 5-minute demo recorded

*What I checked:* the 20 tests pass with the solutions, the starter shows 17 failed and 3 passed, a fresh install with the solutions copied in passes, ruff is clean, and `askcity eval` gives 6/6 and 3/3. The engine lockdown was tested against DuckDB 2.0.1: before it was in place, a direct file read succeeded, which is why the test exists. The Socrata portal and Claude were not called here.
