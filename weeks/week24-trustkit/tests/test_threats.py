from pathlib import Path

from trustkit import questionnaire, threats

ROOT = Path(__file__).resolve().parents[1]


def test_shipped_threat_model_is_complete():
    model = threats.load(ROOT / "security" / "threats.yaml")
    assert threats.check(model, ROOT) == []
    assert threats.coverage(model)["covered"] == ["LLM01", "LLM02", "LLM04", "LLM06", "LLM07"]


def test_checker_catches_the_usual_mistakes():
    base = dict(title="t", component="c", likelihood=3, impact=3)
    model = [
        threats.Threat(
            id="A",
            stride="spoofing",
            status="mitigated",
            controls=[{"name": "x", "evidence": "tests/test_threats.py::test_that_was_renamed"}],
            **base,
        ),
        threats.Threat(id="A", stride="phishing", status="accepted", owasp="LLM11", **base),
        threats.Threat(
            id="B",
            stride="tampering",
            status="mitigated",
            controls=[{"name": "doc", "evidence": "security/data-flow.md"}],
            **base,
        ),
        threats.Threat(
            id="C",
            stride="tampering",
            status="open",
            likelihood=7,
            impact=0,
            title="t",
            component="c",
        ),
    ]
    problems = threats.check(model, ROOT)
    assert "A: evidence tests/test_threats.py::test_that_was_renamed does not exist" in problems
    assert "A: duplicate id" in problems
    assert "A: unknown STRIDE category 'phishing'" in problems
    assert "A: unknown OWASP LLM entry 'LLM11'" in problems
    assert "A: accepted risks need accepted_by" in problems
    assert "B: mitigated, but no control is backed by a test" in problems
    assert "C: likelihood must be 1-5" in problems and "C: impact must be 1-5" in problems


def test_table_orders_by_risk():
    model = threats.load(ROOT / "security" / "threats.yaml")
    rows = threats.table(model).splitlines()[2:]
    assert rows[0].startswith("| 16 | T01") and rows[-1].startswith("| 8 | T05")


def test_questionnaire_shape_and_checks(tmp_path):
    shipped = questionnaire.load(ROOT / "security" / "questionnaire.yaml")
    assert len(shipped) == 24 and len({q.id for q in shipped}) == 24
    assert len(questionnaire.check(shipped, ROOT)) == 24  # all unanswered, for you
    answers = [
        questionnaire.Answer("Q1", "Data", "q", "Yes, always."),
        questionnaire.Answer("Q2", "Data", "q", "TBD"),
        questionnaire.Answer("Q3", "Data", "q", "word " * 130),
        questionnaire.Answer("Q4", "Data", "q", "Yes.", ["security/data-flow.md"]),
        questionnaire.Answer("Q5", "Data", "q", "No.", ["security/missing.md"]),
    ]
    assert questionnaire.check(answers, ROOT) == [
        "Q1: 'yes' with no evidence",
        "Q2: placeholder text",
        "Q3: 130 words (max 120)",
        "Q5: evidence security/missing.md not found",
    ]
