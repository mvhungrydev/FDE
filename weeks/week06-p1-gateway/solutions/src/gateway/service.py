"""Business logic with no HTTP in it: easy to test, easy to explain."""

from gateway.models import Alert, AtRiskCustomer, Customer

# Which county each city the CRM uses sits in. A real deployment would look this
# up; for P1 it's a reviewed table, which is also the honest answer for a demo.
CITY_COUNTY = {
    "dallas": "dallas",
    "fort worth": "tarrant",
    "austin": "travis",
    "houston": "harris",
    "san antonio": "bexar",
    "el paso": "el paso",
}


def at_risk(customers: list[Customer], alerts: list[Alert]) -> list[AtRiskCustomer]:
    """Customers whose city's county has at least one active alert."""
    by_county: dict[str, list[Alert]] = {}
    for alert in alerts:
        for county in alert.areas:
            by_county.setdefault(county, []).append(alert)
    results = []
    for customer in customers:
        county = CITY_COUNTY.get(customer.city.strip().lower())
        if county and county in by_county:
            results.append(
                AtRiskCustomer(customer=customer, county=county, alerts=by_county[county])
            )
    return results
