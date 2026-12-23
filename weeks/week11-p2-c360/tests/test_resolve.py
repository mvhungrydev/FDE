import pytest

from c360 import extract, resolve


def test_norm_name_and_domain():
    assert resolve.norm_name("MESA TILE, L.L.C.") == "mesa tile"
    assert resolve.company_domain("AP@MesaTile.com") == "mesatile.com"
    assert resolve.company_domain("jo12@gmail.com") == ""
    assert resolve.company_domain(None) == ""


def test_ticket_link_order():
    contacts = {"ana.lee@mesatile.com": "CRM-1"}
    domains = {"mesatile.com": "CRM-1", "rio.com": "CRM-2"}
    owner = {"SH-9": "CRM-3"}
    tickets = [
        {"ticket_id": "a", "requester_email": "Ana.Lee@MesaTile.com ", "shipment_id": "SH-9"},
        {"ticket_id": "b", "requester_email": "ops@rio.com", "shipment_id": None},
        {"ticket_id": "c", "requester_email": "jo@gmail.com", "shipment_id": "SH-9"},
        {"ticket_id": "d", "requester_email": "jo@gmail.com", "shipment_id": None},
    ]
    assert resolve.link_tickets(tickets, contacts, domains, owner) == [
        ("a", "CRM-1", "contact_email"),
        ("b", "CRM-2", "email_domain"),
        ("c", "CRM-3", "shipment"),
        ("d", None, "unmatched"),
    ]


@pytest.fixture(scope="module")
def resolved(world):
    con = extract.connect(":memory:")
    extract.upsert(con, "crm_customers", world.crm_customers)
    extract.upsert(con, "accounts", world.accounts)
    extract.upsert(con, "shipments", world.shipments)
    extract.upsert(con, "tickets", world.tickets)
    resolve.run(con)
    yield con
    con.close()


def test_account_matching_quality(resolved, world):
    links = resolved.execute("SELECT crm_id, account_no FROM resolved.customer_links").fetchall()
    right = sum(world.truth_accounts.get(c) == a for c, a in links)
    assert right / len(links) >= 0.99  # precision
    assert right / len(world.truth_accounts) >= 0.98  # recall


def test_ticket_linking_quality(resolved, world):
    rows = resolved.execute("SELECT ticket_id, crm_id FROM resolved.ticket_links").fetchall()
    linked = [(t, c) for t, c in rows if c]
    assert sum(world.truth_tickets[t] == c for t, c in linked) / len(linked) >= 0.99
    assert len(linked) / len(rows) >= 0.93  # coverage


def test_resolve_is_repeatable(resolved):
    before = resolved.execute("SELECT * FROM resolved.customer_links ORDER BY 1").fetchall()
    resolve.run(resolved)
    assert resolved.execute("SELECT * FROM resolved.customer_links ORDER BY 1").fetchall() == before
