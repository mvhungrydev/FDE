import pytest

from llmdesk.evals import Case, _percentile, format_report, load_cases, run_eval
from llmdesk.triage import DATA, Classification

CASES = [
    Case("a", "x", "late", "urgent"),
    Case("b", "y", "billing", "normal"),
    Case("c", "z", "late", "low"),
    Case("d", "w", "pickup", "normal"),
]
ANSWERS = {
    "x": ("late", "urgent"),
    "y": ("billing", "low"),
    "z": ("tracking", "low"),
    "w": ("invalid", "invalid"),
}


def fake_classify(text):
    topic, priority = ANSWERS[text]
    return Classification(
        topic, priority, "", cost=0.001, seconds={"x": 1, "y": 2, "z": 3, "w": 10}[text]
    )


def test_scores():
    report = run_eval(CASES, fake_classify)
    assert report.topic_accuracy == 0.5 and report.priority_accuracy == 0.5
    assert report.invalid == 1 and report.cost == pytest.approx(0.004)
    assert report.p50_seconds == 2.5 and report.p95_seconds == 10
    assert report.confusion[("late", "tracking")] == 1
    assert ("d", "topic", "expected pickup, got invalid") in report.misses


def test_report_text():
    text = format_report("demo", run_eval(CASES, fake_classify))
    assert "topic accuracy      50.0%" in text and "late->tracking x1" in text


def test_percentile_edges():
    assert _percentile([], 0.9) == 0.0 and _percentile([4.0], 0.95) == 4.0


def test_golden_set_is_well_formed():
    cases = load_cases(DATA / "golden.jsonl")
    assert len(cases) == 36 and len({c.id for c in cases}) == 36
    for topic in ("tracking", "damage", "late", "billing", "address", "pickup"):
        assert sum(c.topic == topic for c in cases) == 6
