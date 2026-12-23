"""The whole week in one run, no network needed. Run: uv run python tools/demo.py

A CRM webhook arrives, is processed into the ontology, then a dispatcher signs in
(token from a pretend IdP) and assigns a technician through the API.
"""

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so `tests.idp` imports

from fastapi.testclient import TestClient  # noqa: E402

from brightline.app import SIGNATURE_HEADER, create_app, crm_handler  # noqa: E402
from brightline.oidc import OidcConfig, load_jwks  # noqa: E402
from brightline.ontology import Asset, Customer, Technician, WorkOrder, load_sample  # noqa: E402
from brightline.webhooks import Inbox, process_pending, sign  # noqa: E402
from tests.idp import AUDIENCE, ISSUER, FakeIdP  # noqa: E402

SECRET = b"whsec_demo"
idp, inbox, ontology = FakeIdP(), Inbox(), load_sample()
client = TestClient(
    create_app(
        webhook_secrets=[SECRET],
        inbox=inbox,
        ontology=ontology,
        keys=load_jwks(idp.jwks()),
        oidc=OidcConfig(ISSUER, AUDIENCE),
        role_map={"BL-Dispatch": "dispatcher"},
    )
)

event = {
    "id": "evt_demo_1",
    "type": "customer.updated",
    "data": {"id": "CUST-001", "name": "Renamed In CRM"},
}
body = json.dumps(event).encode()
for attempt in (1, 2):  # the CRM retries: the second delivery is a duplicate
    r = client.post(
        "/webhooks/crm",
        content=body,
        headers={SIGNATURE_HEADER: sign(SECRET, int(time.time()), body)},
    )
    print(f"webhook delivery {attempt}: {r.status_code} {r.json()}")
print("processed:", process_pending(inbox, crm_handler(ontology)))
print("CUST-001 is now:", ontology.get(Customer, "CUST-001").name)

auth = {"Authorization": f"Bearer {idp.token()}"}
print("signed in as:", client.get("/me", headers=auth).json())

order = next(iter(ontology.all(WorkOrder)))
asset = ontology.get(Asset, order.asset_id)
region = ontology.site_of(order).region
tech = next(
    (t for t in ontology.all(Technician) if asset.kind in t.skills and t.region == region), None
)
wrong = next(t for t in ontology.all(Technician) if asset.kind not in t.skills)
print(f"\n{order.id}: {asset.kind} in {region}")
r = client.post(f"/work-orders/{order.id}/assign", json={"technician_id": wrong.id}, headers=auth)
print(f"assign {wrong.id}: {r.status_code} {r.json()}")
if tech:
    r = client.post(
        f"/work-orders/{order.id}/assign", json={"technician_id": tech.id}, headers=auth
    )
    print(f"assign {tech.id}: {r.status_code} status={r.json()['status']}")
print("\naudit log:")
for entry in ontology.audit:
    print(f"  {entry.at:%H:%M:%S} {entry.actor} {entry.action} {entry.params}")
