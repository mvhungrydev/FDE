"""Tests for gateway.service.at_risk."""

from gateway.models import Alert, Customer, Severity
from gateway.service import at_risk


def alert(areas, event="Flood Warning"):
    return Alert(
        id=event, event=event, severity=Severity.SEVERE, headline=None, areas=areas, expires=None
    )


CUSTOMERS = [
    Customer(id=1, name="Ana", city="Dallas"),
    Customer(id=2, name="Ben", city="Austin"),
    Customer(id=3, name="Cy", city="Fort Worth"),
    Customer(id=4, name="Di", city="Atlantis"),  # not in the county table
]


def test_matches_customers_to_alerted_counties():
    results = at_risk(CUSTOMERS, [alert(["dallas", "tarrant"])])
    assert [(r.customer.name, r.county) for r in results] == [("Ana", "dallas"), ("Cy", "tarrant")]


def test_collects_every_alert_for_a_county():
    results = at_risk(CUSTOMERS[:1], [alert(["dallas"], "Flood"), alert(["dallas"], "Heat")])
    assert [a.event for a in results[0].alerts] == ["Flood", "Heat"]


def test_city_matching_ignores_case_and_spaces():
    results = at_risk([Customer(id=9, name="Ed", city="  dALLas ")], [alert(["dallas"])])
    assert len(results) == 1


def test_no_alerts_no_one_at_risk():
    assert at_risk(CUSTOMERS, []) == []
