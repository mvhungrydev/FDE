from pathlib import Path

import pytest
import yaml

from warroom import evals
from warroom.network import Disruption, Network, cut_off
from warroom.optimise import compare, solve
from warroom.tools import numbers_in, run_scenario, ungrounded

ROOT = Path(__file__).resolve().parents[1]
NET = Network.load(ROOT / "network.yaml")

TINY = {
    "products": {"P": {"name": "widget", "bom": {"C": 2}}},
    "suppliers": {"S": {"city": "x", "supplies": {"C": 100}}},
    "plants": {"M": {"city": "y", "makes": {"P": 40}}},
    "dcs": {},
    "customers": {"K": {"city": "z", "demand": {"P": 50}, "penalty": 30}},
    "lanes": [
        {
            "from": "S",
            "to": "M",
            "mode": "ocean",
            "via": "PORT",
            "capacity": 60,
            "cost": 1,
            "days": 20,
        },
        {"from": "S", "to": "M", "mode": "air", "capacity": 100, "cost": 4, "days": 2},
        {"from": "M", "to": "K", "mode": "truck", "capacity": 100, "cost": 2, "days": 1},
    ],
}


@pytest.fixture
def tiny(tmp_path):
    path = tmp_path / "tiny.yaml"
    path.write_text(yaml.safe_dump(TINY))
    return Network.load(path)


def test_tiny_network_by_hand(tiny):
    # The plant can make 40 of the 50 widgets (capacity), needing 80 components:
    # 60 by ocean at 1 + 20 by air at 4 = 140; 40 widgets trucked at 2 = 80;
    # 10 short at 30 = 300. Total 520.
    plan = solve(tiny)
    assert (plan.cost, plan.lane_cost) == (520.0, 220.0)
    assert plan.flows == {(0, "C"): 60.0, (1, "C"): 20.0, (2, "P"): 40.0}
    assert plan.production == {("M", "P"): 40.0}
    assert plan.unmet == {("K", "P"): 10.0}


def test_tiny_network_with_the_port_closed(tiny):
    # All 80 components by air at 4 = 320; 80 trucking; 300 penalty. Total 700.
    plan = solve(tiny, Disruption(frozenset({"PORT"})))
    assert plan.cost == 700.0 and plan.flows[(1, "C")] == 80.0
    delta = compare(solve(tiny), plan)
    assert (delta.extra_cost, delta.extra_lane_cost) == (180.0, 180.0)
    assert delta.newly_short == {} and delta.lanes_stopped == [0] and delta.lanes_started == []


def test_capacity_factor(tiny):
    half = solve(tiny, Disruption(capacity_factor={0: 0.5}))  # ocean down to 30
    assert half.flows[(0, "C")] == 30.0 and half.flows[(1, "C")] == 50.0


def test_cut_off():
    assert cut_off(NET, Disruption()) == {}
    assert cut_off(NET, Disruption(frozenset({"LGB", "OAK", "SAV"}))) == {
        "CU-ACME": ["P1"],
        "CU-BETA": ["P1"],
        "CU-GAMMA": ["P1"],
    }  # P1 needs Busan's C2
    assert cut_off(NET, Disruption(frozenset({"PL-ATL", "DC-CHI"}))) == {
        "CU-ACME": ["P1", "P2"],
        "CU-GAMMA": ["P1"],
    }


def test_long_beach_closure():
    base, plan = solve(NET), solve(NET, Disruption(frozenset({"LGB"})))
    assert base.unmet == {} and base.cost == 21410.0
    assert plan.unmet == {("CU-ACME", "P1"): 90.0, ("CU-BETA", "P1"): 160.0}
    delta = compare(base, plan)
    assert delta.extra_cost == 84680.0 and delta.extra_lane_cost == -7320.0
    assert delta.lanes_stopped == [0, 3, 6] and delta.lanes_started == [1, 2]


def test_run_scenario_rejects_unknown_sites():
    assert run_scenario(NET, ["LAX"]) == {"error": "unknown ports or sites: ['LAX']"}


def test_numbers_in():
    assert numbers_in("costs $84,680 more, 250 units (12.5%) short, lane 3") == [
        84680.0,
        250.0,
        12.5,
        3.0,
    ]


def test_ungrounded():
    out = run_scenario(NET, ["LGB"])
    good = (
        "Closing Long Beach raises weekly cost by $84,680 to $106,090; "
        "CU-BETA is 160 units of P1 short."
    )
    assert ungrounded(good, [out], "What if Long Beach closes for a week?") == []
    bad = "It costs about $85,000 more and delays 3 shipments by 7 days."
    assert ungrounded(bad, [out]) == [85000.0, 7.0]
    assert ungrounded("closed for 2 weeks", [out], "What if it closes for 2 weeks?") == []


def test_scenario_checks():
    s = evals.load(ROOT / "scenarios.yaml")[0]
    out = run_scenario(NET, s.closed)
    assert evals.check(s, out, "Weekly cost becomes $106,090.", [out]) == []
    wrong = {"weekly_cost": 100000.0, "units_short": {"CU-ACME P1": 90.0}}
    assert evals.check(s, wrong, "Roughly 40% more", [out]) == [
        "weekly cost 100000.0 is not the proved 106090.0",
        "short ['CU-ACME P1'] but the plan has ['CU-ACME P1', 'CU-BETA P1']",
        "number 40 is not from any tool",
    ]
    close = {"weekly_cost": 106300.0, "units_short": {"CU-ACME P1": 90.0, "CU-BETA P1": 150.0}}
    assert evals.check(s, close, "", [out]) == ["CU-BETA P1: 150.0 short, plan has 160.0"]


def test_every_scenario_is_still_proved():
    for s in evals.load(ROOT / "scenarios.yaml"):
        out = run_scenario(NET, s.closed)
        assert evals.check(s, out, "", [out]) == [], s.name
