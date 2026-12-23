# Week 11: Operator apps, and P2: Customer 360

**Phase 2, week 5 of 5, and the phase project.** Everything from Weeks 7 to 10 comes together in one system a real operations team could use: an incremental pipeline from three sources, entity resolution with measured quality, dbt models and tests, an ontology with an audited action, and a Streamlit app on top. P2 isn’t skippable, because its data becomes the knowledge base your Phase 3 agent works over.

| Block | Hours | What |
| --- | --- | --- |
| Learn | 6 | Three lessons: how Streamlit works, role-based views and write-back, and the P2 brief with its numbers |
| Build | 12 | `c360`: nine TODOs in seven stages, then ship it |
| Customer drill | 2 | Demo to ShipFast’s head of operations (role-play) |
| Write | 2 | The P2 case study for your portfolio |

**The customer:** ShipFast, the Texas logistics company from Week 7, is back with a bigger problem. Customers live in a **CRM** (exported nightly as CSV). Billing accounts and shipments live in the **operations database** (PostgreSQL, read-only for you, no CDC). Support tickets live in a **helpdesk** with a REST API. The three systems disagree about who a customer is, and the operations lead wants one screen: this customer’s shipments, which are late, their tickets, and a button to escalate.

```
CRM CSV ─────────┐
Postgres ops DB ─┼─> extract (upserts + watermarks) ─> raw ─> resolve ─> dbt ─> marts
Helpdesk API ────┘    (relay, your P1 client)                                     │
                                                       ontology (ShipFast) <─────┘
                                                         │          └─> app.sqlite: escalations + audit log
                                                       Streamlit app
```

**Starter pack:** `week11-p2-c360.zip` (sent in the chat alongside this tab). It installs `relay` from your GitHub repo at tag v0.2.0. If you never pushed it, point `[tool.uv.sources]` at your local folder instead; the README shows how.

```bash
unzip week11-p2-c360.zip && cd c360
uv sync
# Week 7's PostgreSQL must be running. Create ShipFast's role and database once:
psql postgres -f tools/setup_postgres.sql              # Mac (Homebrew)
sudo -u postgres psql -f tools/setup_postgres.sql      # WSL
uv run python tools/make_sources.py                    # CRM CSV, Postgres data, tickets
uv run pytest -q                                       # starter: 11 failed, 20 errors, 8 passed
```

The 20 errors are tests whose shared fixture builds a warehouse, which needs TODO 1. Most of them come alive after Stage 1.

## Lesson 1: How Streamlit works (2 hours)

**The point:** Streamlit turns a Python script into a web app with no HTML or JavaScript. That makes it the fastest way to put data in front of an operations team, and FDEs reach for it constantly for internal tools. It works in one unusual way, and everything else follows from it:

> **Every interaction reruns your whole script, top to bottom.** Typing in a box, clicking a button, or picking from a list all rerun it.

So a widget call like `st.text_input("Find a customer", key="search")` both *draws* the box and *returns its current value*. Code below it simply uses that value. There are no callbacks to wire up, and the script reads like a report.

Three consequences matter in `c360`:

1. **State lives in `st.session_state`.** Widgets with a `key` store their value there, per browser session. Anything else you want to survive a rerun (a draft, a selected row) goes there too.
2. **Expensive things must be cached.** Without caching, every keystroke would reopen the database. `st.cache_resource` keeps **one shared object** (here, the `ShipFast` ontology with its connections) for all users. `st.cache_data` caches **data**, giving each caller a copy, and needs values it can pickle.
3. **Users share cached resources across threads.** Each browser session’s script runs on its own thread, so a shared DuckDB connection must not be used directly from several at once. That’s why `ShipFast._rows` takes `self.wh.cursor()` (a separate cursor) for every query.

**Testing without a browser.** `streamlit.testing.v1.AppTest` runs the script headless and lets you type, click and read the result. `tests/test_ui.py` uses it to check that a viewer can’t see the escalation form and that an ops lead can escalate. It runs in about a second per test.

### Exercise 1.1: cache\_data or cache\_resource?

Why is `get_shipfast` decorated with `@st.cache_resource` and not `@st.cache_data`? What would happen with each?

- Solution

  `cache_data` pickles the return value so it can hand each caller a fresh copy, and a database connection can’t be pickled, so it fails. Even if it worked, every user would get a separate copy, which defeats the point. `cache_resource` returns the *same* object to everyone, which is right for connections, clients and models, and is also why they must be safe to share (the cursor point above). Use `cache_data` for query results, such as a list of regions.

### Exercise 1.2: when not to use Streamlit

The customer later asks for a portal *their* customers log into. Give three reasons Streamlit is the wrong tool for that, and what you’d use instead.

- Solution

  (1) The rerun-everything model gets slow and awkward with hundreds of concurrent users and complex pages. (2) Branding, layout and multi-step flows are limited: a customer-facing product must look like the customer’s product. (3) Its security model assumes trusted internal users, while a portal needs fine-grained, per-tenant authorization everywhere. Use an API (FastAPI, as in P1) with a real front end (React or similar), and keep Streamlit for the internal tools it’s great at.

## Lesson 2: Role-based views and write-back (2 hours)

**The point:** an operator app that only reads is a dashboard. The value, and the risk, starts when it lets people **change** things. Three ideas keep that safe.

### 1. The UI hides; the action decides

`escalation_form` shows the form only to ops leads, which is good usability. But the real rule lives in `ShipFast._check_escalation`. If a page has a bug, an API is added later, or (in Phase 3) an agent calls the action, the rule still holds. Never put a permission check *only* in the UI.

### 2. Writes go to a store you own

Escalations are written to `app.sqlite`, not the warehouse. The warehouse is rebuilt by the pipeline (your write would vanish on the next `dbt build`), it isn’t a system of record, and DuckDB allows one writer per file. On real engagements the write often goes back to a customer system through its API (say, opening a priority ticket in the helpdesk). You’d do that with the outbox pattern from Week 10: record the intent locally in the same transaction, and send it reliably afterwards.

### 3. Audit everything, including refusals

The escalation row and its audit row are written in **one transaction** (`with self.app:`), so you never get an escalation without an audit entry, or the reverse. Refused attempts are audited too: “a viewer tried to escalate SH-0007147 three times” is exactly what a security review asks about. The database also has a **partial unique index**: one *open* escalation per shipment. That’s the backstop when two leads click at the same moment.

### Signing in for real

The starter uses a dev-mode user picker. In production, Streamlit’s built-in `st.login()` does the OIDC flow from Week 10 against the customer’s identity provider. You configure an `[auth]` section in `.streamlit/secrets.toml` (redirect URI, cookie secret, client id and secret, the IdP’s metadata URL), and `st.user` then holds the token’s claims. Map their groups to `Role` exactly as in Week 10. Check the Streamlit docs for your version’s exact settings; this is Stretch goal 1.

### Exercise 2.1: delete the UI check

In your finished `escalation_form`, delete the three lines that stop non-leads. Which test fails? Then sign in as `sam@shipfast.example` (a viewer) and try to escalate. What happens, and what’s in the audit log?

- Solution

  `test_viewer_sees_data_but_cannot_escalate` fails, because the button is now visible. But Sam’s click is still stopped: the page shows *“Not escalated: only an ops lead can escalate”*, and the audit log gains a row `(sam@shipfast.example, refused, only an ops lead can escalate)`. I checked both. That’s the two-layer design working: the UI was wrong, and the rule held anyway.

### Exercise 2.2: two leads, one click

Maria and Lee open the same customer and click Escalate on the same shipment within a millisecond. Both pass `_check_escalation`. Trace what happens, then fix it.

- Hint

  The second `INSERT` breaks the partial unique index. What does `sqlite3` raise, and is it an `ActionRefused`?
- Solution

  The second insert raises `sqlite3.IntegrityError`, and `with self.app:` rolls back that transaction (so no half-written audit row). But the error isn’t an `ActionRefused`, so the UI shows a crash instead of a message. Convert it in `_record_escalation`:

  ```python
  try:
      with self.app:
          ...  # the insert and the audit row, as before
  except sqlite3.IntegrityError:
      self._audit(actor, action, "refused", "already has an open escalation (race)")
      self.app.commit()
      raise ActionRefused(f"{shipment.id} already has an open escalation") from None
  ```

  The check in Python gives a friendly message in the common case. The constraint in the database makes the rare case correct.

## Lesson 3: The P2 brief, and the numbers that prove it (2 hours)

The Overview tab sets four requirements for P2. Here’s how `c360` meets each, and what you’ll measure.

**1. dbt models with tests for freshness, uniqueness and referential integrity.** Every source in `_sources.yml` has a freshness rule on `_loaded_at` (warn after 26 hours, error after 50: one missed nightly run warns, two fail). Keys are `unique` and `not_null`. `relationships` tests check that every shipment and ticket points at a real customer, and every ticket’s shipment exists. `assert_late_rate_in_range.sql` catches the double-counting a bad join causes.

**2. Entity resolution with a measured match rate.** Two problems, two methods:

| CRM to billing threshold | Matches | Precision | Recall |
| --- | --- | --- | --- |
| 0.50 | 1,108 | 0.992 | 0.996 |
| 0.55 | 1,105 | 0.995 | 0.996 |
| **0.60 (chosen)** | **1,101** | **0.995** | **0.992** |
| 0.65 | 1,020 | 1.000 | 0.924 |
| 0.90 | 977 | 1.000 | 0.885 |

Tickets link by the requester’s exact contact email (1,760), else their company’s email domain (455), else the shipment the ticket mentions (131). That leaves 154 of 2,500 (6%) unmatched: personal addresses about no particular shipment. Every link made is correct against the generator’s ground truth. Exact email alone would cover only 70%.

**3. An ontology with Customer, Shipment and Ticket objects, their links, and an Escalate action that writes back with an audit log.** That’s `ontology.py` plus Lesson 2.

**4. A Streamlit app an operations lead could use without help.** Search, one screen per customer, plain labels, and helpful messages when there’s nothing to show. The test is Stage 7: give it to someone who hasn’t seen it.

What the finished warehouse holds: 1,299 customers (1,200 from the CRM plus 99 that only billing knows, a finding to hand the sales team), 12,636 shipments of which 1,769 are late (14%), and 579 still open. A second pipeline run fetched just 3 changed shipments and 1 ticket.

### Exercise 3.1: a stricter threshold

Set `MATCH_AT = 0.65` in `resolve.py`. Which test fails, and why is the drop so sudden?

- Solution

  `test_account_matching_quality` fails: recall drops to 92.4%. About 8% of billing accounts use a personal mailbox (`ap@gmail.com`), so they get no domain points. A perfect name plus the right city scores exactly 0.45 + 0.15 = **0.60**. At 0.65 every one of them is lost, however good the name match. Precision barely moves (0.995 to 1.000), so 0.60 is the better trade-off. Show the customer this table and let them choose.

### Exercise 3.2: what counts as late?

In `fct_shipments.sql`, change the last `else` branch of `is_late` to `else false`, so only delivered shipments can be late. Predict the test result.

- Solution

  `test_late_flag_matches_the_definition` fails with `1388 == 1769`. The 381 missing shipments are still out *past their promised date*, the very ones an operations lead most needs to see. Agree definitions like “late” with the customer in writing, then encode them in one place with a test.

### Exercise 3.3: lose the billing-only customers

Delete the `union all` half of `dim_customers.sql` and run `dbt build`. What fails, and what does dbt do next?

- Solution

  `not_null_fct_shipments_customer_key` fails with **948** rows: shipments belonging to accounts the CRM doesn’t know. dbt then skips everything downstream of the failure (4 nodes, including `customer_360`), so bad data never reaches the app. A test failure is a feature: it stopped you quietly dropping 7.5% of ShipFast’s shipments.

## Build: c360 in seven stages (12 hours)

| Stage | You write | Tests | Time |
| --- | --- | --- | --- |
| 1 | TODO 1 `upsert` (delete-then-insert by key, one transaction) | `tests/test_extract.py` | 1.5 hr |
| 2 | TODO 2 `fetch_shipments`, TODO 3 `fetch_tickets` | `test_extract.py`, `test_postgres.py` | 2 hr |
| 3 | TODO 4 `match_accounts`, TODO 5 `link_tickets` | `test_resolve.py` | 2 hr |
| 4 | TODO 6 `is_late` and `days_late`, then the first real pipeline run | `test_marts.py` | 1.5 hr |
| 5 | TODO 7 `_record_escalation`, TODO 8 `_check_escalation` | `test_ontology.py` | 1.5 hr |
| 6 | TODO 9 `escalation_form`, then run the app | `test_ui.py` | 1.5 hr |
| 7 | Ship it: README, numbers, screenshot, a stranger’s test | All 39 tests | 2 hr |

**Stage 2: the watermark rules.** Both extracts ask for “everything updated after the watermark **minus 10 minutes**”. The overlap costs a few re-read rows, and the upsert makes re-reading harmless. Without it you lose any row that committed late with an earlier timestamp. `sync_incremental` moves the watermark after **each committed batch**, which is safe only because both sources return rows *ordered* by `updated_at`. In `fetch_shipments`, use a **named** psycopg cursor (`pg_conn.cursor(name=...)`): it’s a server-side cursor, so Postgres streams rows in batches instead of sending all 12,636 at once. `tools/ops_schema.sql` indexes `updated_at` so that query stays fast as the table grows.

**Stage 4: the first real run.** Start the helpdesk in one terminal, with `HELPDESK_FAIL_RATE=0.2` so one call in five fails, and run the pipeline in another:

```bash
HELPDESK_FAIL_RATE=0.2 uv run uvicorn tools.helpdesk_server:app --port 8070
uv run python -m c360.pipeline
```

You’ll see `relay` retry the 503s and then a report: 1,200 CRM customers, 1,200 accounts, 12,636 shipments, 2,500 tickets, about 1,101 customer links. My full run took 6 seconds. Run it again: it should fetch only a handful of shipments and tickets (the overlap window). Then check `uv run dbt source freshness --project-dir transform --profiles-dir transform`.

**Stage 6: run the app.**

```bash
uv run streamlit run src/c360/ui.py
```

Search for `CRM-00579` (Caddo Ceramics). You should see 19 shipments in the last 90 days, 47% late, 7 open shipments, and one ticket from a Yahoo address that was traced to the customer through the shipment id it mentioned. Escalate one shipment as Maria, then switch to Sam and check you can’t. Open the Escalations page to see the audit log.

**Stage 7: ship it.** Follow the P2 notes under “Ship it” on the Overview tab. Your README needs the architecture sketch from this tab, the ER and late-shipment numbers from Lesson 3 *as your pipeline measured them*, a screenshot of the customer screen, and a “known limits” section. Then the real test: give the running app to someone who has never seen it and ask them to find a late shipment for a customer and escalate it. Write down every place they hesitated, and fix the two worst.

### Stretch goals

1. **Real sign-in.** Replace the dev picker with `st.login()` against Keycloak (Week 10’s stretch goal) or a free Okta or Entra developer tenant. Map groups to roles; keep the dev picker behind an environment flag for tests.
2. **Write back to the helpdesk.** When a shipment is escalated, also open a high-priority helpdesk ticket. Add `POST /v1/tickets` to the mock, record the intent in an `outbox` table in the same transaction as the escalation, and send it with a worker that retries. The next pipeline run should then link that ticket to the customer.
3. **Schedule it.** Wrap `c360.pipeline` in Dagster assets (Week 9), with an hourly schedule and the dbt tests as asset checks.
4. **Fix the race.** Implement Exercise 2.2 and add a test that inserts a conflicting open escalation directly, then calls `escalate`.

## Customer drill and writing task (4 hours)

### Role-play: “Show me what you built” (45 minutes)

**Setup:** Renee is ShipFast’s head of operations. She has 15 minutes between meetings, she’s never used Streamlit, and she will poke at anything that looks wrong.

**Your goals:**

1. Demo one real workflow, not features: “a customer calls angry; here’s how you see why and escalate in under a minute”.
2. Handle her sharpest question: *“Caddo Ceramics shows 47% late, and that can’t be right.”* (Look at the data first: several of their shipments have sat in `exception` for months and count as late. Is that a carrier problem, or nobody closing exceptions? That’s a finding to raise, not a bug to hide.)
3. Handle her requests without promising everything: “Can my whole team escalate?”, “Why can’t you find 154 of our tickets?”, “Can it email me when something is escalated?”

**To start:** message me “Start Week 11 role-play”.

### Review: “Review my P2” (1 hour)

When your README is done, paste it into the chat with “Review my P2”. I’ll review it as a hiring manager would: what it proves, what’s missing, and what to cut.

### Writing: the P2 case study (2 hours)

Write `docs/case-study.md`, one page, for your portfolio. It’s the version an interviewer reads in three minutes: the customer’s problem in two sentences, the architecture, the three hardest decisions (threshold, where writes go, the definition of late) and why you made them, the measured results, and what you’d do in week two. Write it for an engineering manager who has never heard of ShipFast.

## Done when

- [ ] Exercises 1.1 to 3.3 attempted, each before opening its solution
- [ ] All 39 tests pass, including the two Postgres tests, and `ruff check` is clean
- [ ] The pipeline ran twice against the flaky helpdesk, and the second run fetched only changes
- [ ] `dbt source freshness` passes
- [ ] The README has your measured match rates, a screenshot and known limits
- [ ] Someone who’s never seen the app escalated a shipment without your help
- [ ] Role-play done, and the case study written

**Next week:** Phase 3 begins. Week 12 is LLM APIs: calling models from Python properly, with streaming, tool use, retries, cost control and the first evals. P2’s warehouse is what your agents will work over.
