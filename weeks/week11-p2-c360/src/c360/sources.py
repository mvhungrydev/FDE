"""ShipFast's three systems, generated. Same seed, same world, every time.

- CRM:      customers with a contact email (exported nightly as CSV)
- Ops DB:   billing accounts and shipments (PostgreSQL, read-only for us)
- Helpdesk: support tickets (REST API)

The CRM and ops systems were built by different teams, so the same company is
spelled differently in each, and nothing links them. That is the whole problem.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

AS_OF = date(2026, 11, 30)
START = date(2026, 6, 1)

WORD_A = [
    "Alamo",
    "Bayou",
    "Big Bend",
    "Brazos",
    "Caddo",
    "Cypress",
    "Gulf",
    "Hill Country",
    "Llano",
    "Mesa",
    "Mustang",
    "Palo Duro",
    "Pecos",
    "Rio",
    "Sabine",
    "Stockyard",
    "Texoma",
    "Travis",
    "Uvalde",
    "Waco",
]
WORD_B = [
    "Appliances",
    "Beverages",
    "Books",
    "Ceramics",
    "Coffee",
    "Cycles",
    "Electronics",
    "Furniture",
    "Garden Supply",
    "Hardware",
    "Lighting",
    "Medical Supply",
    "Outdoor",
    "Paper",
    "Pet Supply",
    "Textiles",
    "Tile",
    "Tools",
    "Toys",
    "Wine",
]
SUFFIXES = {
    "LLC": ["L.L.C.", ""],
    "Inc": ["Inc.", "Incorporated", ""],
    "Co": ["Company", ""],
    "Corp": ["Corporation", ""],
    "Supply": ["Supply"],
    "Group": ["Grp", ""],
}
CITIES = ["Dallas", "Houston", "Austin", "San Antonio", "Fort Worth", "El Paso"]
FIRST = [
    "ana",
    "ben",
    "carla",
    "dev",
    "eli",
    "fatima",
    "gus",
    "hana",
    "ivan",
    "jo",
    "kai",
    "luis",
    "mia",
    "nate",
    "olu",
    "priya",
    "quinn",
    "rosa",
    "sam",
    "tara",
]
LAST = [
    "garcia",
    "nguyen",
    "smith",
    "patel",
    "johnson",
    "lee",
    "martinez",
    "brown",
    "davis",
    "lopez",
    "wilson",
    "khan",
]
FREEMAIL = ["gmail.com", "yahoo.com", "outlook.com"]
CARRIERS = ["ShipFast Ground", "ShipFast Express", "Lone Star Freight", "Partner LTL"]
TICKET_TOPICS = [
    ("Where is my shipment {sid}?", "tracking"),
    ("Shipment {sid} arrived damaged", "damage"),
    ("Delivery for {sid} is late", "late"),
    ("Question about invoice", "billing"),
    ("Change delivery address", "address"),
    ("Need a pickup scheduled", "pickup"),
]


def _typo(rng: random.Random, word: str) -> str:
    if len(word) < 5:
        return word
    i = rng.randrange(1, len(word) - 2)
    return word[:i] + word[i + 1] + word[i] + word[i + 2 :]


def _ts(day: date, rng: random.Random) -> datetime:
    return datetime(day.year, day.month, day.day, rng.randrange(7, 20), rng.randrange(60))


@dataclass
class World:
    crm_customers: list[dict] = field(default_factory=list)
    accounts: list[dict] = field(default_factory=list)
    shipments: list[dict] = field(default_factory=list)
    tickets: list[dict] = field(default_factory=list)
    truth_accounts: dict[str, str] = field(default_factory=dict)  # crm_id -> account_no
    truth_tickets: dict[str, str] = field(default_factory=dict)  # ticket_id -> crm_id


def make_world(seed: int = 11, n_customers: int = 1200) -> World:
    rng = random.Random(seed)
    world = World()
    domains: set[str] = set()

    def company() -> dict:
        a, b, suffix = rng.choice(WORD_A), rng.choice(WORD_B), rng.choice(list(SUFFIXES))
        base = (a + b).lower().replace(" ", "")
        domain, n = f"{base}.com", 2
        while domain in domains:
            domain, n = f"{base}{n}.com", n + 1
        domains.add(domain)
        return {"a": a, "b": b, "suffix": suffix, "domain": domain, "city": rng.choice(CITIES)}

    firms = [company() for _ in range(n_customers)]
    for i, firm in enumerate(firms, start=1):
        world.crm_customers.append(
            {
                "crm_id": f"CRM-{i:05d}",
                "company": f"{firm['a']} {firm['b']} {firm['suffix']}",
                "contact_email": f"{rng.choice(FIRST)}.{rng.choice(LAST)}@{firm['domain']}",
                "city": firm["city"],
                "tier": rng.choices(["gold", "silver", "bronze"], [1, 3, 6])[0],
                "updated_at": _ts(START - timedelta(days=rng.randrange(400)), rng).isoformat(),
            }
        )

    # Ops accounts: 92% of CRM firms, written down by a different team, plus firms
    # that only billing knows about (some sharing a name with a CRM firm).
    rows = []
    for idx in rng.sample(range(n_customers), int(n_customers * 0.92)):
        firm = firms[idx]
        a, b, suffix = firm["a"], firm["b"], firm["suffix"]
        if rng.random() < 0.5:
            suffix = rng.choice(SUFFIXES[suffix])
        if rng.random() < 0.10:
            b = _typo(rng, b)
        name = " ".join(p for p in (a, b, suffix) if p)
        if rng.random() < 0.25:
            name = name.upper()
        email_domain = rng.choice(FREEMAIL) if rng.random() < 0.08 else firm["domain"]
        city = firm["city"] if rng.random() < 0.95 else rng.choice(CITIES)
        rows.append(
            {
                "name": name,
                "email": f"{rng.choice(['ap', 'accounts', 'billing'])}@{email_domain}",
                "city": city,
                "crm": idx,
            }
        )
    for _ in range(int(n_customers * 0.08)):
        firm = company()
        if rng.random() < 0.5:
            twin = rng.choice(firms)
            firm["a"], firm["b"] = twin["a"], twin["b"]
        rows.append(
            {
                "name": f"{firm['a']} {firm['b']} {firm['suffix']}",
                "email": f"ap@{firm['domain']}",
                "city": firm["city"],
                "crm": None,
            }
        )
    rng.shuffle(rows)
    for j, row in enumerate(rows, start=1):
        account_no = f"A-{100000 + j}"
        world.accounts.append(
            {
                "account_no": account_no,
                "account_name": row["name"],
                "billing_email": row["email"],
                "city": row["city"],
            }
        )
        if row["crm"] is not None:
            world.truth_accounts[f"CRM-{row['crm'] + 1:05d}"] = account_no

    # Shipments: busier accounts ship more; about one in eight arrives late.
    sid = 0
    days = (AS_OF - START).days
    by_account: dict[str, list[str]] = {}
    for account in world.accounts:
        for _ in range(rng.choice([2, 4, 6, 10, 16, 24])):
            sid += 1
            created = START + timedelta(days=rng.randrange(days + 1))
            promised = created + timedelta(days=rng.randrange(2, 6))
            created_at = _ts(created, rng)
            roll = rng.random()
            if created > AS_OF - timedelta(days=4) and roll < 0.7:
                status, delivered_at = "in_transit", None
            elif roll < 0.02:
                status, delivered_at = "cancelled", None
            elif roll < 0.05:
                status, delivered_at = "exception", None
            else:
                late = rng.random() < 0.12
                arrive = (
                    promised + timedelta(days=rng.randrange(1, 6))
                    if late
                    else created + timedelta(days=rng.randrange(1, (promised - created).days + 1))
                )
                arrive = min(arrive, AS_OF)
                status, delivered_at = "delivered", _ts(arrive, rng)
            shipment_id = f"SH-{sid:07d}"
            by_account.setdefault(account["account_no"], []).append(shipment_id)
            world.shipments.append(
                {
                    "shipment_id": shipment_id,
                    "account_no": account["account_no"],
                    "origin": rng.choice(CITIES),
                    "destination": rng.choice(CITIES),
                    "carrier": rng.choice(CARRIERS),
                    "status": status,
                    "promised_date": promised.isoformat(),
                    "created_at": created_at.isoformat(),
                    "delivered_at": delivered_at.isoformat() if delivered_at else None,
                    "updated_at": (delivered_at or created_at).isoformat(),
                }
            )

    # Tickets: most come from the CRM contact; some from colleagues at the same
    # domain; some from personal addresses nobody can trace.
    account_of = {crm: acc for crm, acc in world.truth_accounts.items()}
    crm_by_id = {c["crm_id"]: c for c in world.crm_customers}
    crm_ids = list(crm_by_id)
    for t in range(1, 2501):
        crm_id = rng.choice(crm_ids)
        customer = crm_by_id[crm_id]
        domain = customer["contact_email"].split("@")[1]
        roll = rng.random()
        if roll < 0.70:
            email = customer["contact_email"]
        elif roll < 0.88:
            email = f"{rng.choice(['ops', 'warehouse', 'shipping'])}@{domain}"
        else:  # a personal address: only a shipment id in the ticket can trace it
            email = f"{rng.choice(FIRST)}{rng.randrange(99)}@{rng.choice(FREEMAIL)}"
        subject_tpl, topic = rng.choice(TICKET_TOPICS)
        shipment_id = None
        account_no = account_of.get(crm_id)
        if "{sid}" in subject_tpl:
            if account_no and by_account.get(account_no):
                shipment_id = rng.choice(by_account[account_no])
            else:
                subject_tpl, topic = "Question about invoice", "billing"
        created = START + timedelta(days=rng.randrange(days + 1))
        created_at = _ts(created, rng)
        status = rng.choices(["open", "pending", "solved"], [2, 1, 6])[0]
        updated_at = created_at + timedelta(hours=rng.randrange(1, 96))
        ticket_id = f"T-{t:06d}"
        world.tickets.append(
            {
                "ticket_id": ticket_id,
                "requester_email": email,
                "subject": subject_tpl.format(sid=shipment_id),
                "topic": topic,
                "shipment_id": shipment_id,
                "status": status,
                "priority": rng.choices(["low", "normal", "high"], [2, 6, 2])[0],
                "created_at": created_at.isoformat(),
                "updated_at": updated_at.isoformat(),
            }
        )
        world.truth_tickets[ticket_id] = crm_id
    return world
