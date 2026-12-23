# c360: P2, ShipFast Customer 360

ShipFast is a Texas logistics company. Its customers live in a CRM, its billing
accounts and shipments in an operations PostgreSQL database, and its support tickets
in a helpdesk with a REST API. None of them agree on who a customer is.

This project joins them up: an incremental pipeline into DuckDB, entity resolution
with measured quality, dbt models and tests, an ontology with an audited Escalate
action, and a Streamlit app an operations lead can use without help.

## Setup (Mac or WSL), once

```bash
uv sync
# PostgreSQL from Week 7 must be running. Create ShipFast's role and database:
psql postgres -f tools/setup_postgres.sql              # Mac (Homebrew)
sudo -u postgres psql -f tools/setup_postgres.sql      # WSL / Linux
uv run python tools/make_sources.py                    # CRM CSV, Postgres ops data, tickets
uv run pytest -q                                       # starter: 11 failed, 20 errors, 8 passed
```

`relay` (your P1 client) installs from your GitHub repo at tag v0.2.0. If you never
pushed it, change `[tool.uv.sources]` to `relay = { path = "../relay", editable = true }`.

## Your nine TODOs

| TODO | Where | What |
| --- | --- | --- |
| 1 | `extract.py` `upsert` | delete-then-insert by key, in one transaction |
| 2 | `extract.py` `fetch_shipments` | poll Postgres since the watermark, with overlap, via a server-side cursor |
| 3 | `extract.py` `fetch_tickets` | page through the helpdesk API with relay since the watermark |
| 4 | `resolve.py` `match_accounts` | block, score, one-to-one: CRM customer to billing account |
| 5 | `resolve.py` `link_tickets` | ticket to customer: email, then domain, then shipment |
| 6 | `transform/models/marts/fct_shipments.sql` | `is_late` and `days_late` |
| 7 | `ontology.py` `_record_escalation` | escalation plus audit row, atomically |
| 8 | `ontology.py` `_check_escalation` | the rules for the Escalate action |
| 9 | `ui.py` `escalation_form` | the role-based escalation form |

`solutions/` mirrors the repo: copy a file over to check your work.

## Run it

```bash
# terminal 1: the helpdesk (HELPDESK_FAIL_RATE=0.2 makes it flaky; relay copes)
HELPDESK_FAIL_RATE=0.2 uv run uvicorn tools.helpdesk_server:app --port 8070
# terminal 2: the pipeline, then the app
uv run python -m c360.pipeline
uv run streamlit run src/c360/ui.py
```

Run the pipeline again: only what changed is fetched. `--full` reloads everything.
