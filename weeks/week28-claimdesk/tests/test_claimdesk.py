from datetime import date, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from claimdesk.approve import NotAllowed, decide, proposed_payout
from claimdesk.checks import check
from claimdesk.claims_api import FileClaimsAPI
from claimdesk.cli import build
from claimdesk.extract import ExtractionError, RegexModel, extract, parse
from claimdesk.models import Claim
from claimdesk.policy import PolicyStore, cover_problems
from claimdesk.route import route
from claimdesk.web import create_app

DATA = Path(__file__).resolve().parents[1] / "data"
POLICIES = PolicyStore.from_csv(DATA / "policies.csv")
CLAIMS = FileClaimsAPI(DATA / "claims_api.json")
NOON = datetime(2026, 12, 21, 12, 0)


def claim(**changes):
    base = dict(
        policy_id="AU-10021",
        loss_date=date(2026, 12, 12),
        notice_date=date(2026, 12, 14),
        damage="windscreen",
        amount=692.0,
        document="invoice",
        vin="1HGCM82633A004352",
        vendor="ClearView Glass",
    )
    return Claim(**(base | changes))


def test_cover_problems():
    assert cover_problems(POLICIES.get("AU-10021"), date(2026, 12, 12)) == []
    assert cover_problems(None, date(2026, 12, 12)) == ["no such policy"]
    assert cover_problems(POLICIES.get("AU-10022"), date(2026, 12, 16)) == [
        "policy has no glass cover"
    ]
    assert cover_problems(POLICIES.get("AU-10023"), date(2026, 12, 15)) == [
        "loss date 2026-12-15 is outside the policy period 2025-06-01 to 2026-05-31"
    ]
    assert cover_problems(POLICIES.get("AU-10023"), date(2026, 4, 1)) == []  # expired now,
    assert cover_problems(POLICIES.get("AU-10025"), date(2026, 12, 1)) == [  # covered then
        "policy is cancelled"
    ]


GOOD = {
    "policy_id": "au-10021",
    "loss_date": "2026-12-12",
    "damage": "windscreen",
    "amount": 692,
    "document": "invoice",
    "vin": "",
    "vendor": None,
}


def test_parse_normalises_and_trusts_nothing():
    c = parse(GOOD, date(2026, 12, 14))
    assert (c.policy_id, c.amount, c.vin, c.vendor) == ("AU-10021", 692.0, None, None)
    with pytest.raises(ExtractionError) as error:
        parse(
            GOOD
            | {
                "policy_id": "10021",
                "loss_date": "2026-12-20",
                "amount": "692",
                "document": "photo",
            },
            date(2026, 12, 14),
        )
    assert error.value.problems == [
        "policy id '10021' is not like AU-12345",
        "loss date 2026-12-20 is after the notice date 2026-12-14",
        "amount '692' is not a positive number",
        "document 'photo' is not invoice or quote",
    ]


def test_parse_reports_missing_fields_first():
    with pytest.raises(ExtractionError) as error:
        parse(GOOD | {"amount": None, "damage": ""}, date(2026, 12, 14))
    assert error.value.problems == ["missing damage", "missing amount"]
    with pytest.raises(ExtractionError, match="not YYYY-MM-DD"):
        parse(GOOD | {"loss_date": "12/12/2026"}, date(2026, 12, 14))


def test_regex_baseline_reads_the_sample_inbox():
    c = extract((DATA / "inbox" / "fnol-002.txt").read_text(), RegexModel())
    assert (c.policy_id, c.loss_date, c.amount, c.document, c.vin) == (
        "AU-10024",
        date(2026, 11, 22),
        1950.0,
        "quote",
        "5YJ3E1EA7KF317000",
    )


def codes(findings):
    return [f.code for f in findings]


def test_checks():
    assert check(claim(), POLICIES, CLAIMS) == []
    late = claim(
        loss_date=date(2026, 10, 1), amount=1600.0, vin="WRONGVIN000000000", document="quote"
    )
    assert codes(check(late, POLICIES, CLAIMS)) == [
        "late_notice",
        "over_limit",
        "vin_mismatch",
        "quote_only",
    ]
    repeat = check(
        claim(policy_id="AU-10024", vin=None, loss_date=date(2026, 11, 22)), POLICIES, CLAIMS
    )
    assert [(f.code, f.severity) for f in repeat] == [("repeat_glass", "fraud")]
    assert "CL-7001 on 2026-11-20" in repeat[0].message
    assert codes(check(claim(policy_id="AU-99999"), POLICIES, CLAIMS)) == ["not_covered"]


def test_a_collision_claim_is_not_a_repeat_glass_claim():
    assert (
        check(claim(loss_date=date(2026, 5, 10), notice_date=date(2026, 5, 12)), POLICIES, CLAIMS)
        == []
    )


def test_route_priority():
    found = check(
        claim(
            policy_id="AU-10022",
            loss_date=date(2026, 12, 16),
            notice_date=date(2026, 12, 17),
            vin=None,
        ),
        POLICIES,
        CLAIMS,
    )
    assert route(found, 310) == "decline_review"
    repeat = check(
        claim(policy_id="AU-10024", vin=None, loss_date=date(2026, 11, 22), document="quote"),
        POLICIES,
        CLAIMS,
    )
    assert route(repeat, 200) == "siu"
    assert route([], 1000.0) == "fast_track"
    assert route([], 1000.01) == "handler"


def test_proposed_payout():
    assert proposed_payout(claim(), POLICIES.get("AU-10021")) == 592.0
    assert proposed_payout(claim(amount=4000), POLICIES.get("AU-10021")) == 1400.0
    assert proposed_payout(claim(amount=60), POLICIES.get("AU-10021")) == 0.0
    assert proposed_payout(claim(), POLICIES.get("AU-10022")) == 0.0


def test_decide_rules():
    d = decide("c1", "fast_track", 592.0, " Ana ", NOON)
    assert (d.outcome, d.approved, d.handler, d.note) == ("paid", 592.0, "Ana", "")
    with pytest.raises(NotAllowed, match="named handler"):
        decide("c1", "fast_track", 592.0, "  ", NOON)
    with pytest.raises(NotAllowed, match="special investigations"):
        decide("c2", "siu", 1950.0, "Ana", NOON)
    with pytest.raises(NotAllowed, match="note is required"):
        decide("c1", "handler", 592.0, "Ana", NOON, amount=500.0)
    with pytest.raises(NotAllowed, match="note is required"):
        decide("c3", "decline_review", 0.0, "Ana", NOON, outcome="declined")
    d = decide(
        "c3",
        "decline_review",
        0.0,
        "Ana",
        NOON,
        outcome="declined",
        note="no glass cover on AU-10022, letter sent",
    )
    assert (d.outcome, d.approved) == ("declined", 0.0)
    assert decide("c1", "handler", 592.0, "Ana", NOON, amount=592.0).note == ""


def test_the_demo_inbox():
    desk = build(DATA)
    got = {c.ref: (c.route, c.proposed) for c in desk.cases.values()}
    assert got == {
        "fnol-001": ("fast_track", 592.0),
        "fnol-002": ("siu", 1950.0),
        "fnol-003": ("decline_review", 0.0),
        "fnol-004": ("decline_review", 0.0),
    }


def test_the_demo_screen():
    desk = build(DATA)
    web = TestClient(create_app(desk))
    assert "fnol-002" in web.get("/").text
    page = web.get("/cases/fnol-002").text
    assert "repeat_glass" not in page and "glass claim CL-7001" in page
    assert "<form" not in page  # SIU cases have no decide form
    bad = web.post("/cases/fnol-001/decide", data={"handler": "Ana", "amount": "500"})
    assert bad.status_code == 422 and "note is required" in bad.text
    ok = web.post(
        "/cases/fnol-001/decide",
        data={"handler": "Ana", "amount": "592.00"},
        follow_redirects=False,
    )
    assert ok.status_code == 303 and desk.cases["fnol-001"].decision.approved == 592.0
    assert "paid by Ana" in web.get("/").text
    assert web.get("/cases/nope").status_code == 404
