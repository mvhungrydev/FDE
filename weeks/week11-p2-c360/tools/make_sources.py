"""Create ShipFast's three source systems on your machine.

    uv run python tools/make_sources.py

- landing/crm_customers.csv            (the CRM export)
- PostgreSQL schema ops (accounts, shipments) at C360_PG_DSN
- data/tickets.json                    (served by tools/helpdesk_server.py)
- data/truth.json                      (the answers, for measuring entity resolution)
"""

import csv
import json

import psycopg

from c360.config import REPO, Settings
from c360.sources import make_world

settings = Settings.from_env()
world = make_world()

settings.landing.mkdir(parents=True, exist_ok=True)
with open(settings.landing / "crm_customers.csv", "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=list(world.crm_customers[0]))
    writer.writeheader()
    writer.writerows(world.crm_customers)

(REPO / "data").mkdir(exist_ok=True)
(REPO / "data" / "tickets.json").write_text(json.dumps(world.tickets, indent=1))
(REPO / "data" / "truth.json").write_text(
    json.dumps({"accounts": world.truth_accounts, "tickets": world.truth_tickets}, indent=1)
)

with psycopg.connect(settings.pg_dsn) as pg, pg.cursor() as cur:
    cur.execute((REPO / "tools" / "ops_schema.sql").read_text())
    with cur.copy(
        "COPY ops.accounts (account_no, account_name, billing_email, city) FROM STDIN"
    ) as copy:
        for a in world.accounts:
            copy.write_row([a["account_no"], a["account_name"], a["billing_email"], a["city"]])
    cols = list(world.shipments[0])
    with cur.copy(f"COPY ops.shipments ({', '.join(cols)}) FROM STDIN") as copy:
        for s in world.shipments:
            copy.write_row([s[c] for c in cols])

print(f"CRM export: {len(world.crm_customers)} customers")
print(f"Postgres ops: {len(world.accounts)} accounts, {len(world.shipments)} shipments")
print(f"Helpdesk: {len(world.tickets)} tickets")
