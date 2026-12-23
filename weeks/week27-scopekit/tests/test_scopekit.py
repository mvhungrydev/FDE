from datetime import date
from pathlib import Path

import yaml

from scopekit import metrics, notes, proposal, sizing
from scopekit.cli import load_metrics

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "shipfast"
TODAY = date(2026, 12, 22)


def test_parse_reads_tags_and_sources():
    text = (
        "# Call\n- FACT: 40% arrive by email (who: Priya, ops)\n"
        'random line\nTODO: not a tag we know\n  * RISK: no API   \nQUOTE: "twice"\n'
    )
    items = notes.parse(text, "call-1")
    assert [(i.tag, i.text, i.who, i.line) for i in items] == [
        ("FACT", "40% arrive by email", "Priya, ops", 2),
        ("RISK", "no API", None, 5),
        ("QUOTE", '"twice"', None, 6),
    ]


def test_example_notes_pass():
    items = notes.load(EXAMPLE)
    assert len(items) == 18 and notes.check(items) == []


def test_notes_check_catches_thin_discovery():
    items = notes.parse('FACT: one thing\nQUOTE: "hm" (who: Leo)\nASSUME: x\n', "call-1")
    assert notes.check(items) == [
        "call-1:1: FACT has no source (who: ...)",
        "only 1 facts; aim for at least 10 before scoping",
        "no DECIDE line: nothing was agreed with the customer",
        "call-1: no ASK; the latest call should end with a next question",
    ]


def test_summary_groups_by_tag():
    text = notes.summary(notes.load(EXAMPLE))
    assert text.startswith("## Agreed\n")
    assert "- the two carriers without an API carry 9% of parcels (Sam, call-2)" in text
    assert text.index("## What we know") < text.index("## Open questions")


def metric(**changes):
    base = dict(
        name="Cycle time",
        unit="days",
        baseline=9.0,
        target=4.0,
        direction="down",
        measured_by="median days from first notice to payment, monthly report",
        owner="Ana",
        by=date(2027, 6, 30),
    )
    return metrics.Metric(**(base | changes))


def test_good_metric_passes():
    assert metrics.check(metric(), TODAY) == []


def test_metric_rules():
    assert metrics.check(metric(baseline=None), TODAY) == [
        "Cycle time: no baseline: measure today's value before promising a change"
    ]
    assert metrics.check(metric(target=12), TODAY) == [
        "Cycle time: target is not better than the baseline"
    ]
    assert metrics.check(metric(direction="sideways"), TODAY)[0] == (
        "Cycle time: direction must be up or down"
    )
    bad = metrics.check(metric(measured_by="the dashboard", owner=" ", by=date(2026, 1, 1)), TODAY)
    assert bad == [
        "Cycle time: say concretely how it is measured",
        "Cycle time: no owner at the customer",
        "Cycle time: the date has passed",
    ]


def test_guardrails_may_hold_steady_but_not_get_worse():
    steady = metric(name="Leakage", kind="guardrail", target=9.0)
    assert metrics.check(steady, TODAY) == []
    assert metrics.check(metric(name="Leakage", kind="guardrail", target=11.0), TODAY) == [
        "Leakage: a guardrail target must not be worse than the baseline"
    ]


def test_metric_sets():
    assert metrics.check_set(load_metrics(EXAMPLE / "metrics.yaml"), TODAY) == []
    assert metrics.check_set([metric()], TODAY) == ["no guardrail: what must not get worse?"]
    four = [metric(name=str(n)) for n in range(4)]
    assert "4 outcome metrics; pick one to three" in metrics.check_set(four, TODAY)


def example_inputs():
    raw = yaml.safe_load((EXAMPLE / "sizing.yaml").read_text())
    return sizing.Inputs(**{k: tuple(v) for k, v in raw.items()})


def test_sizing_low_case_is_pessimistic_everywhere():
    r = sizing.size(example_inputs())
    # low: 200,000 x 0.25 x 2.5 min = 2,083.3 h x $34 = 70,833; run 50,000 x 0.05 = 2,500
    assert round(r.yearly_saving[0]) == 70833 and r.yearly_run_cost[0] == 2500
    assert round(r.net_per_year[0]) == 68333
    # high: 230,000 x 0.28 x 3.5 min = 3,756.7 h x $42 = 157,780; run 64,400 x 0.02 = 1,288
    assert round(r.net_per_year[1]) == 156492
    assert round(r.payback_months[0], 1) == 15.8  # 90,000 build in the low case
    assert round(r.payback_months[1], 1) == 4.6  # 60,000 build in the high case
    assert sizing.verdict(r).startswith("pays back within a year only in the high case")


def test_sizing_that_never_pays_back():
    r = sizing.size(
        sizing.Inputs((1000, 2000), (0.1, 0.2), (1, 2), (30, 40), (2, 3), (50000, 80000))
    )
    assert r.payback_months[0] is None and r.net_per_year[0] < 0
    assert sizing.verdict(r).startswith("does not pay back")


def test_example_proposal_passes():
    chosen = load_metrics(EXAMPLE / "metrics.yaml")
    assert proposal.check((EXAMPLE / "proposal.md").read_text(), chosen) == []


def test_proposal_rules():
    text = (
        "## Problem\nIt is slow.\n## First version\nA seamless AI-powered desk in 10 weeks.\n"
        "## Success metrics\nCycle time goes down.\n"
    )
    problems = proposal.check(text, [metric(), metric(name="Leakage", kind="guardrail")])
    assert problems == [
        "missing sections: Who it is for, Not in scope, Risks and assumptions, Plan and cost, "
        "What we need from you",
        "success metrics section does not mention Leakage",
        "first version takes 10 weeks; keep it to 6",
        "nothing is out of scope; say what the first version will not do",
        "vague word: seamless",
        "vague word: ai-powered",
    ]


def test_proposal_order_and_length():
    swapped = "".join(f"## {s}\ntext 2 weeks\n" for s in reversed(proposal.SECTIONS))
    assert "sections are out of order" in proposal.check(swapped, [])
    long = "".join(f"## {s}\n" + "word " * 100 + "in 4 weeks\n" for s in proposal.SECTIONS)
    assert any(p.startswith("8") and "words; one page" in p for p in proposal.check(long, []))
