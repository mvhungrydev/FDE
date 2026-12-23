import json

import pytest

from shipagent.budget import Budget
from shipagent.loop import CUT_OFF, NUDGE
from tests.conftest import make_agent
from tests.fakeapi import message, text, tool_use

pytestmark = pytest.mark.anyio


def call(name, inp, id_="toolu_1"):
    return message([tool_use(name, inp, id_)], stop="tool_use", model="claude-sonnet-5-5")


def finish(answer="done", complete=True):
    return call("finish", {"answer": answer, "complete": complete}, "toolu_f")


def results_in(request):
    content = request["messages"][-1]["content"]
    return [b for b in content if isinstance(b, dict) and b.get("type") == "tool_result"]


def alternates(messages):
    roles = [m["role"] for m in messages]
    return all(a != b for a, b in zip(roles, roles[1:], strict=False))


async def test_a_run_that_finishes(mcp):
    agent, fake = make_agent(
        mcp,
        call("find_customers", {"query": "Caddo Ceramics"}),
        call("list_shipments", {"customer_key": "CRM-00579", "status": "exception"}),
        finish("CRM-00579 has 6 shipments in exception."),
    )
    state = await agent.run("Does Caddo Ceramics have shipments in exception?")
    assert (state.status, state.stop_reason) == ("done", "finished")
    assert state.answer.startswith("CRM-00579")
    assert [(s.kind, s.name) for s in state.steps] == [
        ("model", "claude-sonnet-5-5"),
        ("tool", "find_customers"),
        ("model", "claude-sonnet-5-5"),
        ("tool", "list_shipments"),
        ("model", "claude-sonnet-5-5"),
        ("tool", "finish"),
    ]
    assert state.cost > 0 and state.model_calls == 3
    first = fake.requests[0]
    assert {t["name"] for t in first["tools"]} >= {"get_shipment", "write_note", "finish"}
    found = json.loads(results_in(fake.requests[1])[0]["content"])
    assert [c["key"] for c in found["result"]] == ["CRM-00579"]
    page = json.loads(results_in(fake.requests[2])[0]["content"])
    assert len(page["items"]) == 6


async def test_notes_reach_the_system_prompt(mcp):
    agent, fake = make_agent(mcp, call("write_note", {"note": "Caddo = CRM-00579"}), finish())
    state = await agent.run("x")
    assert state.notes == ["Caddo = CRM-00579"]
    assert "Caddo = CRM-00579" in fake.requests[1]["system"]
    assert "Caddo" not in fake.requests[0]["system"]


async def test_tool_errors_go_back_and_the_run_continues(mcp):
    agent, fake = make_agent(
        mcp,
        call("get_shipment", {"shipment_id": "7147"}),
        call("get_shipment", {"shipment_id": "SH-0007147"}),
        finish(),
    )
    state = await agent.run("Where is shipment 7147?")
    assert state.status == "done"
    (error,) = results_in(fake.requests[1])
    assert error["is_error"] is True and "SH-0007147" in error["content"]
    assert [s.is_error for s in state.tool_calls()] == [True, False, False]


async def test_the_same_failing_call_three_times_is_a_loop(mcp):
    bad = call("get_shipment", {"shipment_id": "nope"})
    agent, fake = make_agent(mcp, bad, bad, bad, finish())
    state = await agent.run("x")
    assert (state.status, state.stop_reason) == ("stopped", "loop")
    assert len(fake.requests) == 3 and len(state.tool_calls()) == 3


async def test_different_failures_are_not_a_loop(mcp):
    agent, _ = make_agent(
        mcp, *[call("get_shipment", {"shipment_id": f"bad{i}"}) for i in range(4)], finish()
    )
    state = await agent.run("x")
    assert state.stop_reason == "finished"


async def test_text_without_finish_gets_one_nudge(mcp):
    answer = message([text("I think it is delivered.")], model="claude-sonnet-5-5")
    agent, fake = make_agent(mcp, answer, answer)
    state = await agent.run("x")
    assert (state.status, state.stop_reason) == ("done", "no_finish")
    assert state.answer == "I think it is delivered."
    assert fake.requests[1]["messages"][-1]["content"] == NUDGE
    assert alternates(fake.requests[1]["messages"])


async def test_a_cut_off_tool_call_is_dropped_and_retried(mcp):
    cut = message(
        [text("Let me look"), tool_use("get_shipment", {})],
        stop="max_tokens",
        model="claude-sonnet-5-5",
    )
    agent, fake = make_agent(
        mcp, call("get_shipment", {"shipment_id": "SH-0007147"}), cut, finish()
    )
    state = await agent.run("x")
    assert state.status == "done"
    retry = fake.requests[2]["messages"]
    assert alternates(retry)
    assert retry[-1]["role"] == "user" and retry[-1]["content"][-1]["text"] == CUT_OFF
    assert retry[-1]["content"][0]["type"] == "tool_result"  # the earlier result is kept
    assert [s.name for s in state.tool_calls()] == ["get_shipment", "finish"]


async def test_refusal_ends_the_run(mcp):
    agent, _ = make_agent(mcp, message([], stop="refusal", model="claude-sonnet-5-5"))
    state = await agent.run("x")
    assert (state.status, state.stop_reason) == ("failed", "refusal")


async def test_api_errors_after_retries_fail_the_run(mcp):
    agent, _ = make_agent(mcp, 529)
    state = await agent.run("x")
    assert (state.status, state.stop_reason) == ("failed", "api_error: OverloadedError")


async def test_step_budget(mcp):
    loop = [call("get_shipment", {"shipment_id": "SH-0007147"}, f"t{i}") for i in range(5)]
    agent, fake = make_agent(mcp, *loop, budget=Budget(max_model_calls=3))
    state = await agent.run("x")
    assert (state.status, state.stop_reason) == ("stopped", "max_model_calls")
    assert len(fake.requests) == 3


async def test_cost_budget_stops_before_the_call(mcp):
    agent, fake = make_agent(mcp, finish(), budget=Budget(max_cost=0.001))
    state = await agent.run("x")
    assert state.stop_reason == "max_cost" and fake.requests == []


async def test_per_tool_cap(mcp):
    loop = [call("search_policies", {"query": f"q{i}"}, f"t{i}") for i in range(4)]
    agent, _ = make_agent(mcp, *loop, finish(), budget=Budget(max_calls_per_tool=2))
    state = await agent.run("x")
    assert state.stop_reason == "max_calls_per_tool"
    assert len(state.tool_calls()) == 3


async def test_old_results_are_trimmed_in_later_requests(mcp):
    calls = [
        call("list_shipments", {"customer_key": "CRM-00579", "limit": 20}, f"t{i}")
        for i in range(5)
    ]
    agent, fake = make_agent(mcp, *calls, finish(), keep_results=2)
    await agent.run("x")
    last = fake.requests[-1]["messages"]
    texts = [
        b["content"]
        for m in last
        if m["role"] == "user" and isinstance(m["content"], list)
        for b in m["content"]
        if b.get("type") == "tool_result"
    ]
    assert [t.startswith("[trimmed:") for t in texts] == [True, True, True, False, False]


async def test_a_tool_that_crashes_becomes_an_error_result(mcp, monkeypatch):
    async def broken(name, args):
        raise ConnectionError("server went away")

    agent, fake = make_agent(
        mcp,
        call("get_shipment", {"shipment_id": "SH-0007147"}),
        finish("could not reach the server", complete=False),
    )
    monkeypatch.setattr(agent.mcp, "call_tool", broken)
    state = await agent.run("x")
    (error,) = results_in(fake.requests[1])
    assert error["is_error"] and "ConnectionError: server went away" in error["content"]
    assert (state.status, state.stop_reason) == ("stopped", "blocked")


async def test_a_declined_hold_comes_back_to_the_model(mcp, store):
    agent, fake = make_agent(
        mcp,
        call("hold_shipment", {"shipment_id": "SH-0007147", "reason": "customer asked"}),
        finish("Not held: you declined."),
    )
    state = await agent.run("Hold SH-0007147, the customer asked.")
    (result,) = results_in(fake.requests[1])
    assert json.loads(result["content"])["held"] is False
    assert store.shipments["SH-0007147"].status == "in_transit"
    assert state.status == "done"


async def test_runs_save_as_json(mcp, tmp_path):
    agent, _ = make_agent(mcp, call("get_shipment", {"shipment_id": "SH-0007147"}), finish())
    state = await agent.run("x")
    saved = json.loads(state.save(tmp_path).read_text())
    assert saved["status"] == "done" and saved["cost"] == state.cost
    assert [s["name"] for s in saved["steps"]][1] == "get_shipment"
    assert saved["messages"][1]["content"][0]["type"] == "tool_use"
