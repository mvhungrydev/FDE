import pytest

from c360.ontology import ActionRefused, Actor, EscalateShipment, Role, ShipFast

LEAD = Actor(email="maria@shipfast.example", role=Role.OPS_LEAD)
VIEWER = Actor(email="sam@shipfast.example", role=Role.VIEWER)


@pytest.fixture
def sf(warehouse, tmp_path):
    app = ShipFast(warehouse, tmp_path / "app.sqlite")
    yield app
    app.close()


def open_shipment(sf):
    key = sf.wh.execute(
        "SELECT customer_key FROM marts.fct_shipments WHERE is_open ORDER BY shipment_id LIMIT 1"
    ).fetchone()[0]
    return sf.shipments_of(sf.customer(key), open_only=True)[0]


def test_search_and_links(sf):
    found = sf.search_customers("CRM-00001")
    assert found[0].key == "CRM-00001"
    customer = found[0]
    shipments = sf.shipments_of(customer)
    assert shipments and all(s.customer_key == customer.key for s in shipments)
    for ticket in sf.tickets_of(customer):
        assert ticket.customer_key == customer.key


def test_ticket_about_a_shipment(sf):
    sid = sf.wh.execute(
        "SELECT shipment_id FROM marts.fct_tickets WHERE shipment_id IS NOT NULL LIMIT 1"
    ).fetchone()[0]
    assert all(t.shipment_id == sid for t in sf.tickets_about(sf.shipment(sid)))


def test_lead_can_escalate_and_it_is_audited(sf):
    shipment = open_shipment(sf)
    esc = sf.escalate(
        EscalateShipment(
            shipment_id=shipment.id, priority="critical", reason="Customer's line stops on Friday"
        ),
        LEAD,
    )
    assert esc.shipment_id == shipment.id and esc.status == "open"
    assert esc.created_by == LEAD.email and esc.customer_key == shipment.customer_key
    entry = sf.audit_log()[0]
    assert (entry["actor"], entry["outcome"], entry["action"]) == (
        LEAD.email,
        "ok",
        "EscalateShipment",
    )


def test_viewer_is_refused_and_the_attempt_is_audited(sf):
    shipment = open_shipment(sf)
    with pytest.raises(ActionRefused, match="ops lead"):
        sf.escalate(
            EscalateShipment(
                shipment_id=shipment.id, priority="high", reason="I really want this one moving"
            ),
            VIEWER,
        )
    assert sf.escalations() == []
    assert sf.audit_log()[0]["outcome"] == "refused"


def test_only_open_shipments(sf):
    delivered = sf.wh.execute(
        "SELECT shipment_id FROM marts.fct_shipments WHERE status = 'delivered' LIMIT 1"
    ).fetchone()[0]
    with pytest.raises(ActionRefused, match="only open"):
        sf.escalate(
            EscalateShipment(
                shipment_id=delivered, priority="high", reason="Customer says it never arrived"
            ),
            LEAD,
        )


def test_one_open_escalation_per_shipment(sf):
    shipment = open_shipment(sf)
    action = EscalateShipment(
        shipment_id=shipment.id, priority="high", reason="Promised date passed twice now"
    )
    sf.escalate(action, LEAD)
    with pytest.raises(ActionRefused, match="already"):
        sf.escalate(action, LEAD)
    assert len(sf.escalations()) == 1


def test_needs_a_real_reason_and_a_known_shipment(sf):
    with pytest.raises(ActionRefused, match="15"):
        sf.escalate(
            EscalateShipment(shipment_id=open_shipment(sf).id, priority="high", reason="urgent"),
            LEAD,
        )
    with pytest.raises(ActionRefused, match="no shipment"):
        sf.escalate(
            EscalateShipment(
                shipment_id="SH-NOPE", priority="high", reason="Customer says it never arrived"
            ),
            LEAD,
        )


def test_priority_is_validated():
    with pytest.raises(ValueError):
        EscalateShipment(shipment_id="SH-1", priority="whenever", reason="x" * 20)
