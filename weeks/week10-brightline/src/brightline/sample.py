"""Synthetic but realistic data for Week 10. Same seed, same data, every time."""

from __future__ import annotations

import random
from datetime import date, timedelta

WORD_A = [
    "North",
    "Lakeside",
    "Summit",
    "Riverside",
    "Oak",
    "Cedar",
    "Prairie",
    "Lone Star",
    "Bluebonnet",
    "Granite",
    "Trinity",
    "Pecan",
    "Red River",
    "Iron",
    "Silver",
    "Harbor",
    "Eagle",
    "Pioneer",
    "Frontier",
    "Maple",
]
WORD_B = [
    "Plumbing",
    "Dental",
    "Logistics",
    "Builders",
    "Bakery",
    "Electric",
    "Roofing",
    "Auto Repair",
    "Veterinary",
    "Landscaping",
    "Printing",
    "Consulting",
    "Insurance",
    "Fitness",
    "Catering",
    "HVAC",
    "Pharmacy",
    "Realty",
    "Storage",
    "Signs",
]
SUFFIXES = {
    "LLC": ["L.L.C.", "llc", ""],
    "Inc": ["Inc.", "Incorporated", ""],
    "Co": ["Company", "Co.", ""],
    "Ltd": ["Limited", ""],
    "Corp": ["Corporation", "Corp.", ""],
    "Group": ["Grp", "Group"],
    "& Sons": ["and Sons", "& Son"],
}
AREA_CODES = ["214", "469", "972"]


def _typo(rng: random.Random, word: str) -> str:
    if len(word) < 4:
        return word
    i = rng.randrange(1, len(word) - 1)
    if rng.random() < 0.5:
        return word[:i] + word[i + 1 :]  # drop a letter
    return word[:i] + word[i + 1] + word[i] + word[i + 2 :]  # swap two letters


def _phone_format(rng: random.Random, digits: str) -> str:
    a, b, c = digits[:3], digits[3:6], digits[6:]
    return rng.choice([f"({a}) {b}-{c}", f"{a}.{b}.{c}", f"+1 {a} {b} {c}", f"{a}-{b}-{c}"])


def make_accounts(n: int = 3000, seed: int = 10):
    """CRM customers and billing accounts for the same firms, recorded differently.

    Returns (crm, billing, truth) where truth is the set of (crm_id, billing_id) pairs
    that are the same company.
    """
    rng = random.Random(seed)
    phones: set[str] = set()

    def new_company() -> dict[str, str]:
        while True:
            phone = rng.choice(AREA_CODES) + f"{rng.randrange(10**7):07d}"
            if phone not in phones:
                phones.add(phone)
                break
        return {
            "a": rng.choice(WORD_A),
            "b": rng.choice(WORD_B),
            "suffix": rng.choice(list(SUFFIXES)),
            "zip": str(rng.randrange(75001, 75400)),
            "phone": phone,
        }

    companies = [new_company() for _ in range(n)]
    crm = []
    for i, co in enumerate(companies, start=1):
        crm.append(
            {
                "crm_id": f"C{i:05d}",
                "name": f"{co['a']} {co['b']} {co['suffix']}",
                "zip": co["zip"],
                "phone": f"{co['phone'][:3]}-{co['phone'][3:6]}-{co['phone'][6:]}",
            }
        )

    billing_rows = []
    truth: set[tuple[str, str]] = set()
    in_billing = rng.sample(range(n), int(n * 0.85))
    for idx in in_billing:
        co = companies[idx]
        a, b, suffix = co["a"], co["b"], co["suffix"]
        if rng.random() < 0.5:
            suffix = rng.choice(SUFFIXES[suffix])
        if rng.random() < 0.15:
            if rng.random() < 0.5:
                a = _typo(rng, a)
            else:
                b = _typo(rng, b)
        name = " ".join(part for part in (a, b, suffix) if part)
        if rng.random() < 0.2:
            name = name.upper()
        zip_code = co["zip"]
        roll = rng.random()
        if roll < 0.04:
            zip_code = str(rng.randrange(75001, 75400))  # the firm moved
        elif roll < 0.09:
            zip_code = f"{zip_code}-{rng.randrange(10000):04d}"  # ZIP+4
        roll = rng.random()
        if roll < 0.06:
            phone = ""
        elif roll < 0.09:
            phone = _phone_format(rng, rng.choice(AREA_CODES) + f"{rng.randrange(10**7):07d}")
        else:
            phone = _phone_format(rng, co["phone"])
        billing_rows.append({"name": name, "zip": zip_code, "phone": phone, "crm": idx})

    # Billing-only accounts: new firms, some with names that clash with CRM firms.
    for _ in range(int(n * 0.15)):
        co = new_company()
        if rng.random() < 0.5:
            twin = rng.choice(companies)
            co["a"], co["b"] = twin["a"], twin["b"]
        billing_rows.append(
            {
                "name": f"{co['a']} {co['b']} {co['suffix']}",
                "zip": co["zip"],
                "phone": _phone_format(rng, co["phone"]),
                "crm": None,
            }
        )

    rng.shuffle(billing_rows)
    billing = []
    for j, row in enumerate(billing_rows, start=1):
        billing_id = f"B{j:05d}"
        billing.append(
            {
                "billing_id": billing_id,
                "name": row["name"],
                "zip": row["zip"],
                "phone": row["phone"],
            }
        )
        if row["crm"] is not None:
            truth.add((crm[row["crm"]]["crm_id"], billing_id))
    return crm, billing, truth


REGIONS = ["Dallas", "Fort Worth", "Plano"]
SKILLS = ["hvac", "elevator", "fire"]


def make_field_ops(seed: int = 10) -> dict[str, list[dict]]:
    """Customers, sites, assets, technicians and work orders as plain records."""
    rng = random.Random(seed)
    customers = [
        {"id": f"CUST-{i:03d}", "name": f"{rng.choice(WORD_A)} {rng.choice(WORD_B)}"}
        for i in range(1, 21)
    ]
    sites, assets, technicians, work_orders = [], [], [], []
    for i in range(1, 51):
        customer = customers[(i - 1) % len(customers)]
        sites.append(
            {
                "id": f"SITE-{i:03d}",
                "customer_id": customer["id"],
                "name": f"{customer['name']} #{i}",
                "region": rng.choice(REGIONS),
            }
        )
    for i in range(1, 201):
        site = rng.choice(sites)
        assets.append(
            {
                "id": f"AST-{i:04d}",
                "site_id": site["id"],
                "kind": rng.choice(SKILLS),
                "installed": (date(2012, 1, 1) + timedelta(days=rng.randrange(4500))).isoformat(),
            }
        )
    for i in range(1, 13):
        region = REGIONS[(i - 1) % len(REGIONS)]
        skills = sorted(rng.sample(SKILLS, rng.choice([1, 2])))
        technicians.append(
            {"id": f"TECH-{i:02d}", "name": f"Tech {i}", "region": region, "skills": skills}
        )
    for i in range(1, 61):
        asset = rng.choice(assets)
        work_orders.append(
            {
                "id": f"WO-{i:05d}",
                "asset_id": asset["id"],
                "priority": rng.choice(["low", "normal", "urgent"]),
                "summary": f"{asset['kind']} fault reported",
                "status": "open",
            }
        )
    return {
        "customers": customers,
        "sites": sites,
        "assets": assets,
        "technicians": technicians,
        "work_orders": work_orders,
    }
