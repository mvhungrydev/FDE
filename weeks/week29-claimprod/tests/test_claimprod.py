from datetime import date, datetime
from pathlib import Path

import pytest
import yaml
from claimdesk.approve import Decision
from claimdesk.checks import Finding
from claimdesk.claims_api import FileClaimsAPI
from claimdesk.extract import RegexModel
from claimdesk.models import Claim
from claimdesk.policy import PolicyStore

from claimprod import evals, letters, signoff

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = evals.load(ROOT / "data" / "golden.jsonl")
POLICIES = PolicyStore.from_csv(ROOT / "data" / "policies.csv")
CLAIMS = FileClaimsAPI(ROOT / "data" / "claims_api.json")
WORDING = letters.wording(ROOT / "data" / "wording.md")
HOLIDAYS = {date(2026, 12, 25), date(2027, 1, 1)}


def claim_for(g, **changes):
    f = g.fields | changes
    return Claim(
        f["policy_id"],
        date.fromisoformat(f["loss_date"]),
        date(2026, 12, 21),
        "glass",
        f["amount"],
        f["document"],
        f["vin"],
    )


def test_score_fields_counts_failures_as_wrong_everywhere():
    claims = {g.ref: claim_for(g) for g in GOLDEN}
    perfect = evals.score_fields(claims, GOLDEN)
    assert perfect.accuracy == dict.fromkeys(evals.SCORED, 1.0)
    assert (perfect.exact, perfect.failures, perfect.wrong) == (1.0, 0, {})
    claims["fnol-001"] = claim_for(GOLDEN[0], amount=692.004, policy_id="au-10021")  # still right
    claims["fnol-002"] = claim_for(GOLDEN[1], loss_date="2026-11-20")
    claims["fnol-003"] = None
    report = evals.score_fields(claims, GOLDEN)
    assert report.accuracy["loss_date"] == 6 / 8 and report.accuracy["amount"] == 7 / 8
    assert report.wrong["loss_date"] == ["fnol-002", "fnol-003"]
    assert (report.exact, report.failures) == (6 / 8, 1)


def test_severity():
    assert evals.severity("handler", "handler") is None
    assert evals.severity("handler", "fast_track") == "critical"
    assert evals.severity("siu", "handler") == "critical"
    assert evals.severity("decline_review", "handler") == "minor"
    assert evals.severity("fast_track", "decline_review") == "minor"


def test_the_regex_baseline_does_not_pass_the_gate():
    cases = evals.run(GOLDEN, RegexModel(), POLICIES, CLAIMS)
    fields = evals.score_fields({r: c.claim for r, c in cases.items()}, GOLDEN)
    routes = evals.score_routes(cases, GOLDEN)
    assert fields.failures == 2 and fields.wrong["amount"] == ["fnol-005", "fnol-008"]
    assert routes.errors == [
        ("fnol-005", "decline_review", "handler", "minor"),
        ("fnol-008", "fast_track", "handler", "minor"),
    ]
    assert routes.critical == 0 and routes.confusion[("handler", "handler")] == 2
    limits = evals.Thresholds(**yaml.safe_load((ROOT / "thresholds.yaml").read_text()))
    problems = evals.gate(fields, routes, limits, len(GOLDEN))
    assert problems[:2] == [
        "route accuracy 75% below 90%",
        "extraction failed on 2 of 8 (limit 5%)",
    ]
    assert "vin accuracy 75% below 90%" in problems


def test_gate_puts_critical_errors_first():
    fields = evals.FieldReport(dict.fromkeys(evals.SCORED, 1.0), 1.0, 0)
    routes = evals.RouteReport(0.95, evals.Counter(), [("x", "siu", "handler", "critical")])
    assert evals.gate(fields, routes, evals.Thresholds({"amount": 0.98}), 20) == [
        "1 critical routing errors (must be 0)"
    ]


def test_business_days():
    assert letters.business_days_after(date(2026, 12, 21), 15, HOLIDAYS) == date(2027, 1, 13)
    assert letters.business_days_after(date(2026, 12, 18), 1, set()) == date(2026, 12, 21)


def decision(outcome="paid", approved=592.0, note=""):
    return Decision(
        "c1", "handler", outcome, 592.0, approved, "Ana", note, datetime(2026, 12, 21, 10)
    )


def test_no_letter_when_paid_in_full_less_the_deductible():
    policy = POLICIES.get("AU-10021")
    assert letters.letter(decision(), 692.0, policy, [], WORDING, HOLIDAYS) is None


def test_reduced_letter_cites_limit_and_deductible():
    policy = POLICIES.get("AU-10021")
    over = Finding("over_limit", "review", "over the glass limit")
    got = letters.letter(
        decision(approved=1400.0, note="capped at limit"), 1600.0, policy, [over], WORDING, HOLIDAYS
    )
    assert (got.kind, got.clauses, got.due) == ("reduced", ["G-3.1", "G-3.2"], date(2027, 1, 13))
    assert "- G-3.1 Glass limit" in got.text and "will pay $1,400.00" in got.text


def test_decline_letter_and_its_refusals():
    expired = Finding(
        "not_covered",
        "block",
        "loss date 2026-12-15 is outside the policy period 2025-06-01 to 2026-05-31",
    )
    got = letters.letter(
        decision("declined", 0.0, "outside period"),
        540.0,
        POLICIES.get("AU-10023"),
        [expired],
        WORDING,
        HOLIDAYS,
    )
    assert got.clauses == ["GEN-2.1"] and "we have declined your claim of $540.00." in got.text
    with pytest.raises(ValueError, match="must cite a policy clause"):
        letters.letter(decision("declined", 0.0, "no"), 540.0, None, [], WORDING, HOLIDAYS)
    with pytest.raises(ValueError, match=r"not in the wording: \['G-4.1'\]"):
        letters.letter(
            decision("declined", 0.0, "wrong car"),
            450.0,
            None,
            [Finding("vin_mismatch", "review", "x")],
            {"G-1.1": "Glass"},
            HOLIDAYS,
        )


def test_shipped_signoff_passes():
    raw = yaml.safe_load((ROOT / "security" / "signoff.yaml").read_text())
    assert signoff.check(raw, ROOT, date(2026, 12, 22)) == []


def test_signoff_rules():
    raw = {
        "controls": [
            {"id": "A", "owner": "", "status": "open", "evidence": "nope.md", "owasp": ["LLM01"]},
            {
                "id": "B",
                "owner": "x",
                "status": "accepted_risk",
                "until": "2026-01-01",
                "evidence": "https://example.com/risk",
                "owasp": ["LLM02"],
            },
        ],
        "not_applicable": [{"owasp": "LLM09", "reason": " "}],
    }
    problems = signoff.check(raw, ROOT, date(2026, 12, 22))
    assert problems[:6] == [
        "A: no owner",
        "A: still open",
        "A: evidence nope.md does not exist",
        "B: accepted risk with no accepted_by",
        "B: accepted risk needs a future 'until' date",
        "LLM09: not applicable needs a reason",
    ]
    assert problems[6:] == [
        f"LLM{n:02d}: not covered by any control" for n in (3, 4, 5, 6, 7, 8, 10)
    ]
