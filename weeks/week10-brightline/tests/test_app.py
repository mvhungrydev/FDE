import json
import time

import pytest
from fastapi.testclient import TestClient

from brightline.app import SIGNATURE_HEADER, create_app, crm_handler
from brightline.oidc import OidcConfig, load_jwks
from brightline.ontology import Asset, Customer, Status, Technician, WorkOrder, load_sample
from brightline.webhooks import Inbox, process_pending, sign
from tests.idp import AUDIENCE, ISSUER, FakeIdP

SECRET = b"whsec_test"
ROLE_MAP = {"BL-Dispatch": "dispatcher", "BL-Tech": "technician"}


@pytest.fixture(scope="module")
def idp():
    return FakeIdP()


@pytest.fixture
def env(idp):
    inbox, ontology = Inbox(), load_sample()
    app = create_app(
        webhook_secrets=[SECRET],
        inbox=inbox,
        ontology=ontology,
        keys=load_jwks(idp.jwks()),
        oidc=OidcConfig(ISSUER, AUDIENCE),
        role_map=ROLE_MAP,
    )
    return TestClient(app), inbox, ontology


def deliver(client, event, secret=SECRET):
    body = json.dumps(event).encode()
    return client.post(
        "/webhooks/crm",
        content=body,
        headers={SIGNATURE_HEADER: sign(secret, int(time.time()), body)},
    )


def test_webhook_to_ontology(env):
    client, inbox, ontology = env
    event = {
        "id": "evt_42",
        "type": "customer.updated",
        "data": {"id": "CUST-001", "name": "Oak Plumbing (renamed)"},
    }
    assert deliver(client, event).json() == {"accepted": True, "duplicate": False}
    assert deliver(client, event).json() == {"accepted": True, "duplicate": True}
    assert process_pending(inbox, crm_handler(ontology)) == {"done": 1, "errors": 0}
    assert ontology.get(Customer, "CUST-001").name == "Oak Plumbing (renamed)"


def test_badly_signed_webhook_is_401(env):
    client, inbox, _ = env
    response = deliver(client, {"id": "evt_1", "type": "x"}, secret=b"nope")
    assert response.status_code == 401
    assert inbox.pending() == []


def test_signed_but_malformed_event_is_400(env):
    client, _, _ = env
    assert deliver(client, {"type": "no-id"}).status_code == 400


def test_api_needs_a_valid_token(env, idp):
    client, _, _ = env
    assert client.get("/me").status_code == 401
    bad = idp.token(aud="api://other")
    assert client.get("/me", headers={"Authorization": f"Bearer {bad}"}).status_code == 401
    good = client.get("/me", headers={"Authorization": f"Bearer {idp.token()}"})
    assert good.json()["roles"] == ["dispatcher"]


def test_only_dispatchers_assign(env, idp):
    client, _, _ = env
    token = idp.token(groups=["BL-Tech"])
    response = client.post(
        "/work-orders/WO-00001/assign",
        json={"technician_id": "TECH-01"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403


def test_assign_through_the_api_is_audited_as_the_user(env, idp):
    client, _, ontology = env
    order = next(o for o in ontology.all(WorkOrder))
    kind = ontology.get(Asset, order.asset_id).kind
    region = ontology.site_of(order).region
    ontology.sync(Technician(id="T-OK", name="Ok", region=region, skills={kind}))
    auth = {"Authorization": f"Bearer {idp.token()}"}
    response = client.post(
        f"/work-orders/{order.id}/assign", json={"technician_id": "T-OK"}, headers=auth
    )
    assert response.status_code == 200 and response.json()["status"] == Status.ASSIGNED
    assert ontology.audit[-1].actor == "dana@brightline.example"
    again = client.post(
        f"/work-orders/{order.id}/assign", json={"technician_id": "T-OK"}, headers=auth
    )
    assert again.status_code == 409
    missing = client.post(
        "/work-orders/WO-99999/assign", json={"technician_id": "T-OK"}, headers=auth
    )
    assert missing.status_code == 404


def test_open_orders_by_region(env, idp):
    client, _, ontology = env
    auth = {"Authorization": f"Bearer {idp.token()}"}
    dallas = client.get("/work-orders/open", params={"region": "Dallas"}, headers=auth).json()
    assert dallas and all(ontology.site_of(WorkOrder(**o)).region == "Dallas" for o in dallas)
