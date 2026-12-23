from datetime import datetime
from pathlib import Path

import yaml

from adoptkit import adoption, handover
from adoptkit.adoption import Event
from adoptkit.cli import COMMANDS

ROOT = Path(__file__).resolve().parents[1]


def ev(
    ref,
    received,
    decided,
    handler="ana",
    route="fast_track",
    proposed=500.0,
    approved=500.0,
    outcome="paid",
):
    return Event(
        ref,
        datetime.fromisoformat(received),
        datetime.fromisoformat(decided),
        handler,
        route,
        proposed,
        approved,
        outcome,
    )


EVENTS = [
    ev("a", "2027-01-04T09:00", "2027-01-04T11:00"),
    ev("b", "2027-01-05T09:00", "2027-01-06T09:00", handler="ben"),
    ev("c", "2027-01-08T09:00", "2027-01-08T10:30"),
    # received on Sunday 10 January (week 1), decided Monday (week 2): counts in week 2
    ev("d", "2027-01-10T20:00", "2027-01-11T08:00", handler="ben"),
]


def test_weekly():
    report = adoption.weekly(EVENTS, {"2027-W01": 10, "2027-W02": 4})
    assert report == {
        "2027-W01": {"handlers": 2, "decisions": 3, "coverage": 0.3, "median_hours": 2.0},
        "2027-W02": {"handlers": 1, "decisions": 1, "coverage": 0.25, "median_hours": 12.0},
    }
    assert adoption.weekly(EVENTS[:1], {})["2027-W01"]["coverage"] == 0.0


def test_what_counts_as_an_override():
    assert not adoption.overridden(ev("x", "2027-01-04T09:00", "2027-01-04T10:00"))
    assert adoption.overridden(ev("x", "2027-01-04T09:00", "2027-01-04T10:00", approved=450))
    assert adoption.overridden(
        ev("x", "2027-01-04T09:00", "2027-01-04T10:00", outcome="declined", approved=0)
    )
    assert not adoption.overridden(
        ev(
            "x",
            "2027-01-04T09:00",
            "2027-01-04T10:00",
            route="decline_review",
            proposed=0,
            approved=0,
            outcome="declined",
        )
    )
    assert not adoption.overridden(
        ev("x", "2027-01-04T09:00", "2027-01-04T10:00", route="keyed", proposed=0, approved=300)
    )


def test_overrides_flags_only_with_enough_decisions():
    many = [
        ev(
            str(i),
            "2027-01-04T09:00",
            "2027-01-04T10:00",
            handler="dev",
            approved=400 if i < 4 else 500,
        )
        for i in range(10)
    ]
    few = [ev("f", "2027-01-04T09:00", "2027-01-04T10:00", handler="eli", approved=1)]
    stats, flagged = adoption.overrides(many + few + EVENTS[:1])
    assert [(s.handler, s.decisions, s.override_rate) for s in stats] == [
        ("ana", 1, 0.0),
        ("dev", 10, 0.4),
        ("eli", 1, 1.0),
    ]
    assert flagged == ["dev"]


def test_pilot_data():
    events = adoption.load(ROOT / "data" / "events.jsonl")
    claims = yaml.safe_load((ROOT / "data" / "glass_claims.yaml").read_text())
    report = adoption.weekly(events, claims["weeks"])
    assert [r["handlers"] for r in report.values()] == [2, 3, 4, 5]
    assert report["2027-W04"]["coverage"] == 0.616
    assert adoption.improvement(52, report["2027-W04"]["median_hours"]) == 0.856
    assert adoption.overrides(events)[1] == ["dev"]


def test_shipped_handover_passes():
    assert handover.check_docs(ROOT, COMMANDS) == []
    assert handover.check_demo(ROOT / "docs" / "demo-plan.yaml") == []


def test_docs_check(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "README.md").write_text("# X\n## What it does\nTBD\n## Who to call\nme\n")
    (tmp_path / "docs" / "handler-guide.md").write_text(
        "## The queue\n## Deciding a claim\n## When the desk is wrong\n## Getting help\n"
    )
    assert handover.check_docs(tmp_path, ["adoptkit report"]) == [
        "README.md: no 'How to run it' section",
        "README.md: no 'How to roll back' section",
        "README.md: still has TODO or TBD",
        "docs/operations.md: missing",
        "README.md: command 'adoptkit report' is not documented",
    ]


def test_demo_check(tmp_path):
    plan = tmp_path / "plan.yaml"
    plan.write_text(
        yaml.safe_dump(
            {
                "segments": [
                    {"title": "Tour of the code", "kind": "demo", "minutes": 6, "say": "files"},
                    {"title": "Results", "kind": "result", "minutes": 3, "say": "much faster"},
                    {"title": "Thanks", "kind": "lesson", "minutes": 2, "say": "bye"},
                ]
            }
        )
    )
    assert handover.check_demo(plan) == [
        "11 minutes; the demo is at most 10",
        "open with the customer's problem",
        "end with what happens next",
        "no result segment with a measured number",
        "'Tour of the code' is 6 minutes; keep segments to 4",
    ]
