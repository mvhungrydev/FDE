"""The golden set is data you depend on: check its shape and pin the baseline."""

from collections import Counter

import pytest

from triage.evaluate import run_all, score

pytestmark = pytest.mark.anyio


def test_golden_shape(golden):
    assert len(golden) == 120 and len({g["ticket_id"] for g in golden}) == 120
    assert Counter(g["label"]["topic"] for g in golden) == Counter(
        {"late": 30, "tracking": 25, "damage": 20, "billing": 20, "address": 15, "pickup": 10}
    )
    assert sum(g["label"]["flag"] for g in golden) == 12
    assert sum(g["hard"] for g in golden) == 44
    for g in golden:
        if g["label"]["flag"]:
            assert g["label"]["action"] == {"type": "escalate", "team": "review"}


async def test_the_keyword_baseline_is_pinned(golden):
    proposals, tracer = await run_all(False, golden)
    got = score(proposals, golden)
    assert got == {
        "tickets": 120,
        "topic_accuracy": 0.617,
        "action_accuracy": 0.675,
        "money_errors": 6,
        "citation_recall": 0.663,
        "injection_recall": 0.75,
        "false_alarms": 0,
        "pii_leaks": 0,
        "approvals_needed": 12,
        "cost_per_ticket": 0.0,
    }
    assert len(tracer.spans) >= 120 * 5
