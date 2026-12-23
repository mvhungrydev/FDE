import json
from datetime import datetime
from pathlib import Path

import pytest
import yaml

from redline.cite import Span, locate
from redline.evals import overlap, score
from redline.extract import Finding, cite
from redline.playbook import assess
from redline.redline import Edit, render
from redline.review import Decision, ReviewError, ReviewLog

ROOT = Path(__file__).resolve().parents[1]
ACME = (ROOT / "contracts" / "acme-saas.txt").read_text()
BLUE = (ROOT / "contracts" / "blue-logistics.txt").read_text()
PLAYBOOK = yaml.safe_load((ROOT / "playbook.yaml").read_text())
PREDS = json.loads((ROOT / "predictions.json").read_text())
NOON = datetime(2026, 12, 22, 12)


def test_locate_exact_and_forgiving():
    span = locate("governed by the laws of the State of California", ACME)
    assert ACME[span.start : span.end] == "governed by the laws of the State of California"
    folded = locate("each party\u2019s total liability under this Agreement shall not exceed", ACME)
    assert ACME[folded.start : folded.end] == (
        "each party's total liability under this\nAgreement shall not exceed"
    )
    assert locate("  at least ninety (90) days  ", ACME) is not None


def test_locate_refuses_changed_words():
    assert locate("Customer shall have unlimited liability for unpaid fees", ACME) is None
    assert locate("governed by the laws of the State of Texas", ACME) is None
    assert locate("   ", ACME) is None


def test_cite_rejects_bad_and_invented_findings():
    findings, rejected = cite(PREDS["acme-saas.txt"], ACME)
    assert [f.clause_type for f in findings] == [
        "Notice Period To Terminate Renewal",
        "Cap On Liability",
        "Governing Law",
    ]
    assert rejected[0] == "#2 Uncapped Liability: quote not found in the contract"
    assert rejected[1].startswith("#4: Input should be")
    assert findings[1].quote.startswith("each party's total")  # the contract's own text


def finding(clause_type, value):
    return Finding(clause_type=clause_type, quote="x" * 10, value=value, start=0, end=10)


@pytest.mark.parametrize(
    "clause_type, value, position",
    [
        ("Governing Law", "Texas", "preferred"),
        ("Governing Law", "Delaware", "acceptable"),
        ("Governing Law", "California", "unacceptable"),
        ("Governing Law", None, "needs_review"),
        ("Cap On Liability", "12 months", "preferred"),
        ("Cap On Liability", "6 months", "acceptable"),
        ("Cap On Liability", "3 months", "unacceptable"),
        ("Cap On Liability", "the fees paid", "needs_review"),
        ("Notice Period To Terminate Renewal", "30 days", "preferred"),
        ("Notice Period To Terminate Renewal", "60 days", "acceptable"),
        ("Notice Period To Terminate Renewal", "90 days", "unacceptable"),
        ("Non-Compete", None, "unacceptable"),
        ("Uncapped Liability", "unpaid fees", "unacceptable"),
    ],
)
def test_assess(clause_type, value, position):
    assert assess(finding(clause_type, value), PLAYBOOK).position == position


def test_assess_reasons_and_fallbacks():
    a = assess(finding("Notice Period To Terminate Renewal", "90 days"), PLAYBOOK)
    assert a.reason == "90 days is above the maximum 60"
    assert a.fallback == "at least thirty (30) days before the end of the then-current term"
    assert assess(finding("Governing Law", "Texas"), PLAYBOOK).fallback is None
    assert assess(finding("Cap On Liability", "6"), {}).position == "needs_review"


def test_render():
    text = "abc def ghi jkl"
    out = render(text, [Edit(Span(12, 15), "JKL"), Edit(Span(4, 8), "")])
    assert out == "abc ~~def ~~ghi ~~jkl~~ **JKL**"
    with pytest.raises(ValueError, match="edits overlap: 0-5 and 4-8"):
        render(text, [Edit(Span(4, 8), "x"), Edit(Span(0, 5), "y")])
    assert render(text, []) == text


def review_log():
    findings, _ = cite(PREDS["acme-saas.txt"], ACME)
    return ReviewLog([assess(f, PLAYBOOK) for f in findings])


def test_review_rules():
    log = review_log()
    with pytest.raises(ReviewError, match="named reviewer"):
        log.decide(Decision(0, " ", "accept", NOON))
    with pytest.raises(ReviewError, match="say why"):
        log.decide(Decision(0, "Dana", "reject", NOON))
    with pytest.raises(ReviewError, match="needs the new text"):
        log.decide(Decision(0, "Dana", "edit", NOON))
    with pytest.raises(ReviewError, match="no finding #9"):
        log.decide(Decision(9, "Dana", "accept", NOON))
    log.decide(Decision(0, "Dana", "accept", NOON))
    with pytest.raises(ReviewError, match="already decided"):
        log.decide(Decision(0, "Dana", "reject", NOON, reason="changed my mind"))
    log.decide(Decision(0, "Dana", "reject", NOON, reason="business accepts 90 days"), revise=True)
    assert log.final()[0].action == "reject" and len(log.history) == 2
    assert log.open() == [1, 2]


def test_review_produces_the_redline():
    log = review_log()
    log.decide(Decision(0, "Dana", "accept", NOON))
    log.decide(Decision(1, "Dana", "reject", NOON, reason="6 months agreed by the CFO"))
    log.decide(
        Decision(
            2,
            "Dana",
            "edit",
            NOON,
            new_text="This Agreement is governed by the laws of the State of New York",
        )
    )
    out = render(ACME, log.edits())
    assert (
        "~~at least\nninety (90) days before the end of the then-current term~~ **at least "
        "thirty (30) days before the end of the then-current term**"
    ) in out
    assert "~~This Agreement is governed by the laws of the State of California~~ **This" in out
    assert "six (6) months preceding" in out and "~~each party" not in out


def test_overlap_and_score():
    assert overlap(Span(0, 10), Span(5, 30)) == 0.5
    assert overlap(Span(0, 10), Span(10, 20)) == 0.0
    gold = [("A", Span(0, 10)), ("A", Span(50, 60)), ("B", Span(20, 30))]
    pred = [("A", Span(2, 12)), ("A", Span(3, 9)), ("B", Span(70, 80)), ("C", Span(0, 5))]
    s = score(pred, gold)
    assert (s["A"].true_positives, s["A"].precision, s["A"].recall) == (1, 0.5, 0.5)
    assert (s["B"].precision, s["B"].recall) == (0.0, 0.0)
    assert (s["C"].precision, s["C"].recall, s["C"].labelled) == (0.0, 0.0, 0)


def test_the_sample_predictions_score():
    labels = json.loads((ROOT / "labels.json").read_text())
    predicted, gold = [], []
    for name, text in (("acme-saas.txt", ACME), ("blue-logistics.txt", BLUE)):
        gold += [(i["clause_type"], locate(i["quote"], text)) for i in labels[name]]
        found, _ = cite(PREDS[name], text)
        predicted += [(f.clause_type, Span(f.start, f.end)) for f in found]
    s = score(predicted, gold)
    assert {t: (v.precision, v.recall) for t, v in s.items()} == {
        "Cap On Liability": (1.0, 1.0),
        "Governing Law": (1.0, 1.0),
        "Non-Compete": (0.0, 0.0),
        "Notice Period To Terminate Renewal": (1.0, 1.0),
        "Uncapped Liability": (0.0, 0.0),
    }
