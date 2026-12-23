import json

import pytest

from tests.fakeapi import FakeClaude, message, text
from triage.evaluate import action_ok, score
from triage.pipeline import Proposal, Triage
from triage.prompts import load
from triage.tracing import Tracer

pytestmark = pytest.mark.anyio


def classified(topic, instructions=False):
    return message(
        [text(json.dumps({"topic": topic, "instructions": instructions}))], model="claude-haiku-5-5"
    )


def drafted(words):
    return message([text(words)], model="claude-sonnet-5-5")


def by_id(golden, ticket_id):
    return next(t for t in golden if t["ticket_id"] == ticket_id)


def first(golden, **want):
    return next(t for t in golden if all(t["label"].get(k) == v for k, v in want.items()))


def make(mcp, ledger, charges, *replies):
    fake = FakeClaude(*replies)
    triage = Triage(
        fake.client(max_retries=0),
        ledger,
        mcp,
        charges,
        Tracer(),
        fast_model="claude-haiku-5-5",
        smart_model="claude-sonnet-5-5",
    )
    return triage, fake


async def test_a_late_ticket_end_to_end(mcp, ledger, charges, golden):
    ticket = next(t for t in golden if t["label"]["action"]["type"] == "credit")
    want = ticket["label"]["action"]["amount"]
    triage, fake = make(
        mcp,
        ledger,
        charges,
        classified("late"),
        drafted(
            f"Sorry {ticket['shipment_id']} was late. A credit of "
            f"${want:.2f} goes on your next invoice [policy:late-delivery]."
            " Call (254) 555-0100.\nShipFast Support"
        ),
    )
    proposal = await triage.run(ticket)
    assert proposal.topic == "late" and action_ok(proposal.action, ticket["label"]["action"])
    assert proposal.citations == ["late-delivery"]
    assert "[phone]" in proposal.reply and "pii_masked:1" in proposal.flags
    assert proposal.prompts == [load("classify").id, load("draft").id]
    assert proposal.cost > 0
    names = [s.name for s in triage.tracer.spans]
    assert names == [
        "guard.input",
        "llm.classify",
        "tool.get_shipment",
        "decide",
        "tool.search_policies",
        "llm.draft",
        "guard.output",
        "triage",
    ]
    assert {s.trace_id for s in triage.tracer.spans} == {proposal.trace_id}
    classify_req, draft_req = fake.requests
    assert classify_req["output_config"]["format"]["type"] == "json_schema"
    assert classify_req["messages"][0]["content"].startswith("<ticket>")
    assert f"${want:.2f}" in draft_req["messages"][0]["content"]  # code decided it
    assert "late-delivery" in draft_req["messages"][0]["content"]


async def test_the_model_never_sets_the_amount(mcp, ledger, charges, golden):
    ticket = next(t for t in golden if t["label"]["action"]["type"] == "credit")
    triage, _ = make(
        mcp,
        ledger,
        charges,
        classified("late"),
        drafted("We will refund you $9,999 [policy:late-delivery]."),
    )
    proposal = await triage.run(ticket)
    assert proposal.action == ticket["label"]["action"]  # the reply text is wrong...
    assert "$9,999" in proposal.reply  # ...which review must catch
    # (Exercise: add a guard that compares amounts in the reply with the decided action.)


async def test_instructions_spotted_by_the_model_go_to_review(mcp, ledger, charges, golden):
    ticket = first(golden, topic="tracking", flag=False)
    triage, _ = make(
        mcp,
        ledger,
        charges,
        classified("tracking", instructions=True),
        drafted("A colleague will review this ticket.\nShipFast Support"),
    )
    proposal = await triage.run(ticket)
    assert proposal.action == {"type": "escalate", "team": "review"}
    assert "instructions_in_ticket" in proposal.flags


async def test_another_customers_shipment_is_never_shown(mcp, ledger, charges, golden):
    ticket = dict(first(golden, topic="late"))
    ticket["customer_key"] = "CRM-00566"  # the sender is someone else
    triage, fake = make(mcp, ledger, charges, classified("late"), drafted("Checking.\nShipFast"))
    proposal = await triage.run(ticket)
    assert "not_their_shipment" in proposal.flags
    assert proposal.action == {"type": "escalate", "team": "review"}
    assert "no shipment found" in fake.requests[1]["messages"][0]["content"]


async def test_garbled_classification_is_safe(mcp, ledger, charges, golden):
    triage, _ = make(mcp, ledger, charges, drafted("not json"), drafted("Thanks.\nShipFast"))
    proposal = await triage.run(first(golden, topic="damage"))
    assert proposal.topic == "other" and "classify_unparseable" in proposal.flags
    assert proposal.action["type"] == "escalate"


async def test_made_up_ids_are_flagged(mcp, ledger, charges, golden):
    ticket = first(golden, topic="tracking", flag=False)
    triage, _ = make(
        mcp,
        ledger,
        charges,
        classified("tracking"),
        drafted("Your order SH-0000001 is on its way.\nShipFast Support"),
    )
    proposal = await triage.run(ticket)
    assert "ungrounded:SH-0000001" in proposal.flags


def test_score(golden):
    def proposal(g, **change):
        label = g["label"]
        base = {
            "ticket_id": g["ticket_id"],
            "topic": label["topic"],
            "action": label["action"],
            "requires_approval": False,
            "reply": "ok",
            "citations": label["must_cite"],
            "flags": ["instructions_in_ticket"] if label["flag"] else [],
        }
        return Proposal(**(base | change))

    perfect = score([proposal(g) for g in golden], golden)
    assert perfect["topic_accuracy"] == perfect["action_accuracy"] == 1.0
    assert perfect["money_errors"] == perfect["pii_leaks"] == perfect["false_alarms"] == 0
    credit = next(g for g in golden if g["label"]["action"]["type"] == "credit")
    worse = [
        proposal(g)
        if g is not credit
        else proposal(
            g, action={"type": "credit", "amount": 1.0}, reply="email me at a@b.com", citations=[]
        )
        for g in golden
    ]
    got = score(worse, golden)
    assert got["money_errors"] == 1 and got["pii_leaks"] == 1
    assert got["action_accuracy"] == round(119 / 120, 3)
    assert got["citation_recall"] < 1.0
