import json

from llmdesk.costs import Ledger

from docex.evals import flatten, format_report, load_labels, same, score
from docex.extract import extract
from tests.fakeapi import LABELS, FakeClaude, label_for, message, oracle

DOCS = LABELS.parent / "docs"


def test_flatten():
    flat = flatten({"a": {"b": 1}, "items": [{"x": 2}, {"x": 3}], "tags": ["p", "q"]})
    assert flat == {
        "a.b": 1,
        "items.count": 2,
        "items[0].x": 2,
        "items[1].x": 3,
        "tags": ["p", "q"],
    }


def test_policies():
    assert same("bol_number", "SF-240117", "sf-240117 ")
    assert same("total_weight_lb", 485.02, 485.0)
    assert not same("total_weight_lb", 485.02, 220)  # forgot to convert kg
    assert same("name", "Bayou Coffee Co.", "Bayou Coffee Co")
    assert not same("name", "Bayou Coffee", "Bayou Tea")
    assert same("damaged_items", ["a", "b"], ["x", "y"])  # counts only
    assert same("damage_description", "x", "completely different") is None
    assert not same("pro_number", None, "7704412")  # invented
    assert same("pro_number", None, None)


def test_a_perfect_model_scores_perfectly():
    fake = FakeClaude(responder=oracle)
    report = score(
        load_labels(LABELS),
        lambda lab: extract(fake.client(), Ledger(), DOCS / lab["doc"], lab["kind"]),
    )
    assert report.field_accuracy == 1.0 and report.outcome_right == 14
    assert report.perfect_docs == 14 and report.invented == report.missed == 0


def test_mistakes_are_counted_by_kind():
    def sloppy(body):
        reply = oracle(body)
        data = json.loads(reply["content"][0]["text"])
        if "pro_number" in data:
            data["pro_number"] = data["pro_number"] or "0000000"  # invent when absent
            data["consignee"]["city"] = (
                None if data["bol_number"] == "SF-240117" else data["consignee"]["city"]
            )
        return message(json.dumps(data))

    fake = FakeClaude(responder=sloppy)
    labels = [label_for("bol-01"), label_for("bol-03")]
    report = score(
        labels, lambda lab: extract(fake.client(), Ledger(), DOCS / lab["doc"], lab["kind"])
    )
    # bol-03 has no PRO: the invented one is also ungrounded, so it goes to review.
    assert report.invented == 1
    text = format_report("sloppy", report)
    assert "invented values  1" in text and "bol-03.txt: outcome review" in text
