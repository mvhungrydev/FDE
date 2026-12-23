import json

import pytest
from mcp import MCPError

pytestmark = pytest.mark.anyio


async def test_discovery_carries_instructions_and_version(mcp):
    assert mcp.protocol_version == "2026-07-28"
    assert "SH-0007147" in mcp.instructions


async def test_index_and_template_are_listed(mcp):
    assert [str(r.uri) for r in (await mcp.list_resources()).resources] == ["kb://policies"]
    templates = (await mcp.list_resource_templates()).resource_templates
    assert [t.uri_template for t in templates] == ["kb://policies/{doc_id}"]


async def test_index_lists_only_current_public_policies(mcp, store):
    index = json.loads((await mcp.read_resource("kb://policies")).contents[0].text)
    assert len(index) == len(store.current_public_policies())
    assert all(store.policies[e["uri"].rsplit("/", 1)[1]].audience == "public" for e in index)


async def test_read_a_policy(mcp, store):
    doc = store.current_public_policies()[0]
    result = await mcp.read_resource(f"kb://policies/{doc.doc_id}")
    content = result.contents[0]
    assert content.mime_type == "text/markdown"
    assert content.text.startswith(f"# {doc.title}")


async def test_internal_and_superseded_policies_are_not_found(mcp, store):
    hidden = [
        p for p in store.policies.values() if p.audience != "public" or p.superseded_by is not None
    ]
    assert {p.audience for p in hidden} >= {"internal"} and any(p.superseded_by for p in hidden)
    for doc in hidden + [None]:
        uri = f"kb://policies/{doc.doc_id if doc else 'no-such-doc'}"
        with pytest.raises(MCPError) as err:
            await mcp.read_resource(uri)
        assert err.value.error.code == -32602  # 2026-07-28: not found is invalid params
        assert "no policy" in err.value.error.message  # same answer whether hidden or absent


async def test_prompts_are_listed_with_arguments(mcp):
    prompts = {p.name: p for p in (await mcp.list_prompts()).prompts}
    assert set(prompts) == {"draft_reply", "customer_brief"}
    assert [a.name for a in prompts["draft_reply"].arguments] == ["ticket_id"]
    assert prompts["draft_reply"].arguments[0].required


async def test_draft_reply_attaches_the_facts(mcp, store):
    ticket = next(
        t for t in store.tickets.values() if t.shipment_id and t.shipment_id in store.shipments
    )
    result = await mcp.get_prompt("draft_reply", {"ticket_id": ticket.ticket_id})
    assert len(result.messages) == 1 and result.messages[0].role == "user"
    text = result.messages[0].content.text
    customer = store.customers[ticket.customer_key]
    shipment = store.shipments[ticket.shipment_id]
    for fact in (
        ticket.subject,
        customer.name,
        customer.tier,
        shipment.status,
        shipment.promised_date,
        "search_policies",
        "Never promise",
    ):
        assert fact in text


async def test_draft_reply_without_a_shipment(mcp, store):
    ticket = next(t for t in store.tickets.values() if not t.shipment_id)
    text = (
        (await mcp.get_prompt("draft_reply", {"ticket_id": ticket.ticket_id}))
        .messages[0]
        .content.text
    )
    assert "Shipment SH-" not in text and store.customers[ticket.customer_key].name in text


async def test_unknown_ticket_is_invalid_params(mcp):
    with pytest.raises(MCPError) as err:
        await mcp.get_prompt("draft_reply", {"ticket_id": "T-999999"})
    assert err.value.error.code == -32602
