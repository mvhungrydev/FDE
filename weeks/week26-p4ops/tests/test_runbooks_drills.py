from datetime import date, datetime
from pathlib import Path

import pytest
import yaml

from p4ops import drill, runbooks

ROOT = Path(__file__).resolve().parents[1]
ALERTS = yaml.safe_load((ROOT / "alerts.yaml").read_text())["alerts"]
TODAY = date(2026, 12, 22)


def test_shipped_runbooks_are_ready():
    assert runbooks.check(ROOT / "runbooks", ALERTS, ROOT, TODAY) == []


def write(folder, name, alerts, sections=runbooks.SECTIONS, reviewed="2026-12-01", body=""):
    text = (
        f"---\nalerts: {alerts}\nseverity: page\nowner: me\nreviewed: {reviewed}\n---\n"
        + "".join(f"## {s}\nx\n" for s in sections)
        + body
    )
    (folder / name).write_text(text)


def test_checker_finds_what_on_call_would_miss(tmp_path):
    write(tmp_path, "a.md", "[p3-latency-p95]", body="Run scripts/fix-it.sh\n")
    write(
        tmp_path,
        "b.md",
        "[p3-latency-p95, p3-made-up]",
        sections=("Symptoms", "Mitigate"),
        reviewed="2025-01-01",
    )
    problems = runbooks.check(tmp_path, ["p3-latency-p95", "p3-cost"], ROOT, TODAY)
    assert "a.md: refers to scripts/fix-it.sh, which does not exist" in problems
    assert any(p.startswith("b.md: sections ['Impact', 'Diagnose'") for p in problems)
    assert "b.md: not reviewed in the last 180 days" in problems
    assert "b.md: p3-latency-p95 is already covered by a.md" in problems
    assert "b.md: covers unknown alert p3-made-up" in problems
    assert "no runbook for alert p3-cost" in problems


def at(minute):
    return datetime(2026, 12, 28, 3, 0) + __import__("datetime").timedelta(minutes=minute)


EVENTS = [
    drill.Event("fault_injected", at(0), "removed SG from endpoint"),
    drill.Event("alert_fired", at(3), "p3-bedrock-probe-failed"),
    drill.Event("acknowledged", at(16)),
    drill.Event("mitigated", at(28), "terraform revert"),
    drill.Event("resolved", at(40)),
]


def test_measure_and_grade():
    times = drill.measure(EVENTS)
    assert times == {"detect": 3.0, "acknowledge": 13.0, "mitigate": 28.0}
    assert drill.grade(times) == ["acknowledge: 13.0 min (target 10)"]
    never = drill.measure([EVENTS[0], EVENTS[1]])
    assert never["mitigate"] is None and "mitigate: never happened" in drill.grade(never)


def test_bad_timelines_are_refused():
    with pytest.raises(ValueError, match="starts with fault_injected"):
        drill.measure(EVENTS[1:])
    with pytest.raises(ValueError, match="unknown event"):
        drill.measure([*EVENTS, drill.Event("coffee", at(5))])


def test_postmortem_skeleton():
    text = drill.postmortem("Bedrock endpoint drill", EVENTS)
    assert text.startswith("# Postmortem: Bedrock endpoint drill")
    assert "| 3.0 min | 13.0 min | 28.0 min |" in text
    assert "**Targets:** acknowledge: 13.0 min (target 10)" in text
    assert "- 03:03 alert fired: p3-bedrock-probe-failed" in text
    assert "## Actions (owner, date)" in text
