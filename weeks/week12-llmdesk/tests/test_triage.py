import pytest

from llmdesk.costs import Ledger
from llmdesk.triage import classify, draft_reply, parse_classification
from tests.fakeapi import FakeClaude, message, text


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("topic: late\npriority: urgent", ("late", "urgent")),
        ("Topic:  Damage \nPRIORITY: low.", ("damage", "low")),
        (
            "Sure! Here you go:\ntopic: billing\npriority: normal\nHope that helps",
            ("billing", "normal"),
        ),
        ("topic: refund\npriority: normal", ("invalid", "normal")),
        ("topic: late", ("late", "invalid")),
        ("I think this is about a late delivery.", ("invalid", "invalid")),
        ("", ("invalid", "invalid")),
    ],
)
def test_parse(raw, expected):
    assert parse_classification(raw) == expected


def test_classify_request_is_built_for_a_5_5_model():
    fake = FakeClaude(message([text("topic: pickup\npriority: normal")]))
    label = classify(fake.client(), Ledger(), "Need a pickup Tuesday")
    assert (label.topic, label.priority, label.valid) == ("pickup", "normal", True)
    sent = fake.requests[0]
    assert "temperature" not in sent  # 400 on Claude 5.5 models
    assert sent["thinking"] == {"type": "disabled"}
    assert sent["output_config"] == {"effort": "low"}
    assert sent["messages"][0]["content"].startswith("<ticket>")


def test_draft_caches_the_policy_and_offers_the_tool():
    fake = FakeClaude(
        message([text("Hi Marta, your shipment is in El Paso.")], model="claude-sonnet-5-5")
    )
    run = draft_reply(fake.client(), Ledger(), "¿Dónde está SH-0006021?", lambda **_: {})
    sent = fake.requests[0]
    assert sent["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert "ShipFast customer support policy" in sent["system"][0]["text"]
    assert [t["name"] for t in sent["tools"]] == ["get_shipment"]
    assert sent["max_tokens"] >= 1000  # room for adaptive thinking
    assert run.text.startswith("Hi Marta")
