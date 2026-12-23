from opsview.canary import Limits, Stats, decide
from opsview.slo import SLO, Event, alerts, budget_left, burn_rate

SLO_99 = SLO("proposals without error", 0.99)
NOW = 1_000_000.0


def traffic(minutes, per_minute, error_share, end=NOW):
    events = []
    for m in range(minutes):
        for i in range(per_minute):
            at = end - m * 60 - i
            events.append(Event(at, good=(i / per_minute) >= error_share))
    return events


def test_burn_rate():
    events = traffic(60, 10, 0.10)  # 10% errors against a 1% budget
    assert round(burn_rate(SLO_99, events, NOW, 3600), 6) == 10.0
    assert burn_rate(SLO_99, [], NOW, 3600) == 0.0


def test_a_real_outage_pages():
    events = traffic(60, 10, 0.20)  # 20% errors for an hour: burn 20x
    firing = alerts(SLO_99, events, NOW)
    assert any(a.startswith("page") and "60 min" in a for a in firing)


def test_a_blip_that_is_over_does_not_page():
    healthy = traffic(3 * 24 * 60, 10, 0.0)  # three days of normal traffic
    blip = [Event(NOW - 600 - i * 3, good=False) for i in range(200)]  # 10-20 min ago
    assert burn_rate(SLO_99, healthy + blip, NOW, 3600) > 14.4  # the hour looks bad...
    assert burn_rate(SLO_99, healthy + blip, NOW, 300) == 0.0  # ...but it has stopped
    assert alerts(SLO_99, healthy + blip, NOW) == []


def test_slow_leak_opens_a_ticket_not_a_page():
    events = [Event(NOW - m * 60, good=(m % 50 != 0)) for m in range(3 * 24 * 60)]  # 2%
    firing = alerts(SLO_99, events, NOW)
    assert len(firing) == 1 and firing[0].startswith("ticket")


def test_budget_left():
    events = [Event(NOW - i, good=i >= 5) for i in range(1000)]  # 0.5% errors
    assert round(budget_left(SLO_99, events, NOW), 6) == 0.5


BASE = Stats(
    tickets=5000,
    errors=20,
    p95_seconds=6.0,
    cost_per_ticket=0.0040,
    golden_runs=120,
    golden_correct=114,
)


def test_canary_promotes_when_everything_holds():
    canary = Stats(400, 2, 6.2, 0.0041, 60, 57)
    assert decide(BASE, canary) == ("promote", ["within every limit"])


def test_canary_waits_for_enough_data():
    action, reasons = decide(BASE, Stats(50, 0, 6.0, 0.004, 10, 10))
    assert action == "wait" and "50/200 tickets" in reasons[0]


def test_canary_rolls_back_on_any_breach_even_early():
    action, reasons = decide(BASE, Stats(60, 0, 6.0, 0.0090, 12, 12))  # cost doubled
    assert action == "rollback" and reasons[0].startswith("cost")
    quality = Stats(400, 1, 6.0, 0.004, 60, 50)  # 83% vs 95%
    action, reasons = decide(BASE, quality)
    assert action == "rollback" and "golden accuracy 83.3% vs 95.0%" in reasons
    slow = decide(BASE, Stats(400, 1, 9.0, 0.004, 60, 57), Limits(max_p95_ratio=1.25))
    assert slow[0] == "rollback" and "p95 9.0s vs 6.0s" in slow[1]
