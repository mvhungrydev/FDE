import pytest

pytestmark = pytest.mark.anyio


async def test_five_read_only_tools_and_one_action(mcp):
    tools = (await mcp.list_tools()).tools
    assert [t.name for t in tools] == [
        "find_customers",
        "get_shipment",
        "list_shipments",
        "tickets_for",
        "search_policies",
        "hold_shipment",
    ]
    assert all(t.annotations.read_only_hint for t in tools[:5])
    hold = tools[5].annotations
    assert hold.destructive_hint and not hold.read_only_hint
    assert all(t.description for t in tools)


async def test_tool_schemas_come_from_type_hints(mcp):
    tools = {t.name: t for t in (await mcp.list_tools()).tools}
    params = tools["list_shipments"].input_schema
    assert params["required"] == ["customer_key"]
    status = params["properties"]["status"]
    assert {"in_transit", "exception"} <= set(status["anyOf"][0]["enum"])
    assert tools["get_shipment"].output_schema["properties"]["status"]["type"] == "string"


async def test_get_shipment_returns_structured_content(mcp, store):
    result = await mcp.call_tool("get_shipment", {"shipment_id": " sh-0007147 "})
    assert not result.is_error
    assert result.structured_content["shipment_id"] == "SH-0007147"
    assert result.structured_content == store.shipments["SH-0007147"].model_dump()
    assert "SH-0007147" in result.content[0].text  # text too, for older clients


@pytest.mark.parametrize(
    "bad, expect", [("7147", "not a shipment id"), ("SH-9999999", "no shipment SH-9999999")]
)
async def test_get_shipment_errors_are_tool_errors(mcp, bad, expect):
    result = await mcp.call_tool("get_shipment", {"shipment_id": bad})
    assert result.is_error  # the model sees this and can correct itself
    assert expect in result.content[0].text


async def test_list_shipments_pages_through_everything(mcp, store):
    key = "CRM-00579"
    seen, cursor, pages = [], None, 0
    while True:
        args = {"customer_key": key, "limit": 7} | ({"cursor": cursor} if cursor else {})
        page = (await mcp.call_tool("list_shipments", args)).structured_content
        seen += [s["shipment_id"] for s in page["items"]]
        pages += 1
        cursor = page["next_cursor"]
        if cursor is None:
            break
    mine = store.shipments_of(key)
    assert sorted(seen) == sorted(s.shipment_id for s in mine) and len(seen) == len(set(seen))
    assert pages == -(-len(mine) // 7)
    dates = [store.shipments[s].created_at for s in seen]
    assert dates == sorted(dates, reverse=True)


async def test_list_shipments_status_filter_and_bad_cursor(mcp, store):
    page = await mcp.call_tool(
        "list_shipments", {"customer_key": "CRM-00579", "status": "delivered", "limit": 50}
    )
    assert {s["status"] for s in page.structured_content["items"]} == {"delivered"}
    bad = await mcp.call_tool(
        "list_shipments", {"customer_key": "CRM-00579", "cursor": "not-a-cursor"}
    )
    assert bad.is_error and "invalid cursor" in bad.content[0].text
    missing = await mcp.call_tool("list_shipments", {"customer_key": "CRM-99999"})
    assert missing.is_error and "find_customers" in missing.content[0].text


async def test_schema_validation_happens_before_your_code(mcp):
    result = await mcp.call_tool("list_shipments", {"customer_key": "CRM-00579", "status": "lost"})
    assert result.is_error


async def test_find_customers(mcp, store):
    target = store.customers["CRM-00579"]
    by_name = (
        await mcp.call_tool("find_customers", {"query": target.name.split()[0].upper()})
    ).structured_content
    assert target.key in [c["key"] for c in by_name["result"]]
    by_key = (await mcp.call_tool("find_customers", {"query": "crm-0057"})).structured_content
    assert by_key["result"][0]["key"].startswith("CRM-0057")
    capped = await mcp.call_tool("find_customers", {"query": "a", "limit": 500})
    assert len(capped.structured_content["result"]) <= 25
    empty = await mcp.call_tool("find_customers", {"query": "  "})
    assert empty.is_error


async def test_tickets_for_needs_exactly_one_filter(mcp):
    both = await mcp.call_tool("tickets_for", {})
    assert both.is_error and "exactly one" in both.content[0].text


async def test_search_policies_only_current_public(mcp, store):
    hits = (
        await mcp.call_tool(
            "search_policies", {"query": "damaged freight claim photos", "limit": 5}
        )
    ).structured_content["result"]
    assert hits
    current = {f"kb://policies/{p.doc_id}" for p in store.current_public_policies()}
    assert {h["uri"] for h in hits} <= current


async def test_unknown_tool_comes_back_as_an_error_result(mcp):
    result = await mcp.call_tool("delete_everything", {})
    assert result.is_error and "Unknown tool" in result.content[0].text


async def test_the_confirmation_is_not_a_parameter_the_model_fills(mcp):
    hold = next(t for t in (await mcp.list_tools()).tools if t.name == "hold_shipment")
    assert set(hold.input_schema["properties"]) == {"shipment_id", "reason"}
