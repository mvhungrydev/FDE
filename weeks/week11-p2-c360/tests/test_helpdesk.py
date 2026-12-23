import httpx

from c360.helpdesk import TicketStore, transport
from tests.conftest import API_KEY, helpdesk_client

TICKETS = [{"ticket_id": f"T-{i}", "updated_at": f"2026-07-{i:02d}T10:00:00"} for i in range(1, 11)]


def test_pages_cover_everything_once():
    store = TicketStore(TICKETS)
    items = list(helpdesk_client(store).paginate("/v1/tickets", {"limit": 3}))
    assert [t["ticket_id"] for t in items] == [f"T-{i}" for i in range(1, 11)]


def test_updated_since_filters():
    page = TicketStore(TICKETS).page("2026-07-08T10:00:00", None, 100)
    assert [t["ticket_id"] for t in page["items"]] == ["T-9", "T-10"]
    assert page["next_page_token"] is None


def test_wrong_key_is_401():
    http = httpx.Client(transport=transport(TicketStore(TICKETS), API_KEY))
    response = http.get("http://helpdesk.test/v1/tickets", headers={"Authorization": "Bearer nope"})
    assert response.status_code == 401


def test_upsert_moves_a_ticket_to_the_end():
    store = TicketStore(TICKETS)
    store.upsert({"ticket_id": "T-1", "updated_at": "2026-08-01T00:00:00"})
    assert store.tickets[-1]["ticket_id"] == "T-1" and len(store.tickets) == 10
