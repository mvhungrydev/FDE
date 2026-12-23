from pathlib import Path

import pytest

from delaydesk import model
from delaydesk.causes import Explanation, explain, reported_cause
from delaydesk.chain import day_of, trace
from delaydesk.cli import evaluate
from delaydesk.evals import agreement, agrees
from delaydesk.flights import Leg, load

DATA = Path(__file__).resolve().parents[1] / "data" / "flights.csv"
DF = load(DATA)


def leg(name, dep, arr, arr_delay, **causes):
    return Leg(name, "A", "B", dep, arr, 0, arr_delay, causes)


def test_trace_by_hand():
    legs = [
        leg("f1", 360, 480, 90, WEATHER_DELAY=90.0),  # 90 late
        leg("f2", 525, 645, 60),  # turn 45: inherits 45
        leg("f3", 735, 855, 20),  # turn 90: inherits 0 -> root
        leg("f4", 890, 1000, 40),
    ]  # turn 35: inherits 0 (20 - 35)
    assert [(x.leg.flight, x.inherited) for x in trace(legs, "f2")] == [("f1", 0), ("f2", 45)]
    assert [x.leg.flight for x in trace(legs, "f3")] == ["f3"]
    assert [x.leg.flight for x in trace(legs, "f1")] == ["f1"]
    with pytest.raises(KeyError):
        trace(legs, "f9")


def test_inheriting_less_than_15_minutes_does_not_count():
    legs = [leg("f1", 360, 480, 50), leg("f2", 516, 600, 20)]  # turn 36: inherits 14
    assert [x.leg.flight for x in trace(legs, "f2")] == ["f2"]


def test_a_real_three_leg_chain():
    legs = day_of(DF, "N105LS", "2026-09-06")
    chain = trace(legs, "LS1053 2026-09-06")
    # LS1052 landed 149 late with a 90-minute turn: 59 carried in.
    # LS1051 landed 82 late with a 45-minute turn: 37 carried in. LS1051 inherited nothing.
    assert [(x.leg.flight, x.inherited) for x in chain] == [
        ("LS1051 2026-09-06", 0),
        ("LS1052 2026-09-06", 37),
        ("LS1053 2026-09-06", 59),
    ]
    e = explain(chain)
    assert (e.root_cause, e.inherited, e.arr_delay) == ("weather", 59, 56)


def test_reported_cause():
    assert reported_cause({"WEATHER_DELAY": 82.0, "NAS_DELAY": 11.0}) == "weather"
    assert reported_cause({"CARRIER_DELAY": 20.0, "LATE_AIRCRAFT_DELAY": 35.0}) == "late aircraft"
    assert reported_cause({"CARRIER_DELAY": 30.0, "WEATHER_DELAY": 30.0}) == "carrier"  # tie
    assert reported_cause({}) is None
    assert reported_cause({"CARRIER_DELAY": 0.0}) is None


def explanation(root, inherited):
    return Explanation("f", 40, ["f"], root, inherited)


def test_agrees():
    assert agrees(explanation("weather", 30), "late aircraft")
    assert not agrees(explanation("weather", 5), "late aircraft")
    assert agrees(explanation("carrier", 0), "carrier")
    assert not agrees(explanation("carrier", 30), "carrier")  # it was carried in
    assert not agrees(explanation("weather", 0), "carrier")
    assert not agrees(explanation("weather", 0), None)


def test_agreement_on_the_sample():
    r = evaluate(DATA)
    assert (r.n, r.rate) == (200, 0.94)
    assert r.confusion[("air traffic", "late aircraft")] == 7
    assert agreement([]).rate == 0.0


def test_leakage_check():
    assert model.check_features(model.FEATURES) == []
    assert model.check_features(["dep_hour", "DEP_DELAY", "prev_arr_delay", "late"]) == [
        "DEP_DELAY",
        "prev_arr_delay",
        "late",
    ]
    with pytest.raises(ValueError, match="leak the answer"):
        model.train(DF, "2026-11-15", ["dep_hour", "ARR_DELAY"])


def test_split_by_time():
    train, test = model.split_by_time(DF, "2026-11-15")
    assert train["FL_DATE"].max() < test["FL_DATE"].min()
    assert len(train) + len(test) == len(DF)
    with pytest.raises(ValueError, match="empty"):
        model.split_by_time(DF, "2030-01-01")


def test_the_model_beats_a_coin_and_the_features_matter():
    _, report = model.train(DF, "2026-11-15")
    assert report.auc >= 0.7 and (report.train_rows, report.test_rows) == (2925, 621)
    _, weak = model.train(DF, "2026-11-15", ["dep_hour", "dow", "origin", "dest", "block_min"])
    assert weak.auc < report.auc - 0.1
