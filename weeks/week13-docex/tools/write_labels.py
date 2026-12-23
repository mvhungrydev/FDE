# ruff: noqa: E501  (a data file)
"""Writes data/labels/*.json: what a careful person would extract from each document,
and whether it should go straight through ("ok") or to a person ("review").
Edit labels here so every change is a reviewed diff."""

import json
from pathlib import Path


def party(name, street, city, state, postal, country="US"):
    return {
        "name": name,
        "street": street,
        "city": city,
        "state": state,
        "postal_code": postal,
        "country": country,
    }


def item(pieces, desc, lb, cls, hazmat=False, un=None):
    return {
        "pieces": pieces,
        "description": desc,
        "weight_lb": lb,
        "freight_class": cls,
        "hazmat": hazmat,
        "un_number": un,
    }


def bol(
    number, date, carrier, pro, shipper, consignee, items, pieces, weight, special, hazmat=False
):
    return {
        "bol_number": number,
        "ship_date": date,
        "carrier": carrier,
        "pro_number": pro,
        "shipper": shipper,
        "consignee": consignee,
        "items": items,
        "total_pieces": pieces,
        "total_weight_lb": weight,
        "hazmat": hazmat,
        "special_instructions": special,
    }


MESA = party("Mesa Tile LLC", "2100 Industrial Pkwy", "Austin", "TX", "78744")
LABELS = {
    "bol-01": (
        "bol",
        "ok",
        bol(
            "SF-240117",
            "2026-11-14",
            "ShipFast Ground",
            "7704412",
            MESA,
            party("Caddo Ceramics", "88 Kiln Rd", "Waco", "TX", "76705"),
            [
                item(4, "Porcelain floor tile, palletized", 3200, "55"),
                item(1, "Grout and adhesive, palletized", 640, "60"),
            ],
            5,
            3840,
            "Liftgate required. Call 254-555-0110 before delivery.",
        ),
    ),
    "bol-02": (
        "bol",
        "ok",
        bol(
            "SF-240133",
            "2026-11-18",
            "Lone Star Freight",
            "5512098",
            party("Pecos Hardware Inc", "410 W Main St", "San Antonio", "TX", "78205"),
            party("Big Bend Tools Co", "9 Ranch Rd 170", "Alpine", "TX", "79830"),
            [
                item(2, "Hand tools, boxed, on skid", 1200, "70"),
                item(1, "Steel shelving kit", 850, "85"),
            ],
            3,
            2050,
            None,
        ),
    ),
    "bol-03": (
        "bol",
        "ok",
        bol(
            "SF-240150",
            "2026-11-20",
            "ShipFast Express",
            None,
            party("Bayou Coffee Co.", "1500 Navigation Blvd", "Houston", "TX", "77003"),
            party("Hill Country Cafe Supply", "300 Main St", "Fredericksburg", "TX", "78624"),
            [
                item(6, "Roasted coffee beans in bags on pallet", 1080, "55"),
                item(2, "Espresso machine parts (boxed)", 160, "85"),
            ],
            8,
            1240,
            "Driver needs pallet jack. Do not stack.",
        ),
    ),
    "bol-04": (
        "bol",
        "review",
        bol(
            "SF-240161",
            "2026-11-19",
            "ShipFast Ground",
            "7704599",
            party("Alamo Lighting Corp", "77 Commerce St", "San Antonio", "TX", "78205"),
            party("Rio Hardware Supply", "450 Border Ave", "Laredo", "TX", "78040"),
            [
                item(
                    3,
                    "UN1263, Paint, 3, PG II (fixture coating), drums",
                    1050,
                    "55",
                    True,
                    "UN1263",
                ),
                item(5, "LED fixtures, boxed", 400, "92.5"),
            ],
            8,
            1450,
            "Hazmat placards required. Deliver weekdays 8-4 only.",
            hazmat=True,
        ),
    ),
    "bol-05": (
        "bol",
        "ok",
        bol(
            "SF-240170",
            "2026-11-21",
            "Partner LTL",
            None,
            party("Brazos Books", "12 University Dr", "College Station", "TX", "77840"),
            party("Llano Paper Co", "80 Mill St", "Llano", "TX", "78643"),
            [item(10, "Cartons of paperback books", 620, "60")],
            10,
            620,
            None,
        ),
    ),
    # The document itself is wrong: lines add up to 1,770 lb, the total says 1,950.
    "bol-06": (
        "bol",
        "review",
        bol(
            "SF-240184",
            "2026-11-23",
            "ShipFast Ground",
            "7704630",
            party("Waco Electronics Inc", "5 Tech Dr", "Waco", "TX", "76701"),
            party("Sabine Appliances LLC", "1200 Gulf Fwy", "Beaumont", "TX", "77701"),
            [
                item(3, "Refrigerators, crated", 1350, "125"),
                item(2, "Washing machines, crated", 420, "125"),
            ],
            5,
            1950,
            "Inside delivery.",
        ),
    ),
    "bol-07": (
        "bol",
        "ok",
        bol(
            "SF-240190",
            "2026-11-18",
            "Lone Star Freight",
            "5512177",
            party("Ceramica del Norte SA", "Av. Industrial 300", "Monterrey", "NL", "64000", "MX"),
            MESA,
            [item(6, "Ceramic wall tile, palletized", 2400, "55")],
            6,
            2400,
            "Appointment required.",
        ),
    ),
    "bol-08": (
        "bol",
        "ok",
        bol(
            "SF-240199",
            "2026-11-24",
            "ShipFast Express",
            None,
            party("Texoma Toys", "400 Lake Rd", "Denison", "TX", "75020"),
            party("Gulf Toys Outlet", "22 Seawall Blvd", "Galveston", "TX", "77550"),
            [
                item(4, "Plush toys", 88.18, None),
                item(2, "Board games", 66.14, None),
                item(1, "Wooden train sets", 55.12, None),
                item(3, "Puzzles", 99.21, None),
                item(2, "Kites", 176.37, None),
            ],
            12,
            485.02,
            None,
        ),
    ),
    "claim-01": (
        "claim",
        "ok",
        {
            "claimant_company": "Caddo Ceramics",
            "contact_name": "Tara Nguyen",
            "contact_email": "tara.nguyen@caddoceramics.com",
            "shipment_id": "SH-0007147",
            "delivered_date": "2026-11-21",
            "damage_description": "Two of four tile pallets arrived with crushed corner boxes; about 40 tiles cracked.",
            "damaged_items": ["Pallet of porcelain tile", "Pallet of porcelain tile"],
            "claimed_amount_usd": 1240.50,
            "photos_attached": True,
            "noted_on_receipt": True,
            "language": "en",
        },
    ),
    "claim-02": (
        "claim",
        "ok",
        {
            "claimant_company": "Bayou Coffee",
            "contact_name": None,
            "contact_email": "ops@bayoucoffee.com",
            "shipment_id": "SH-0004402",
            "delivered_date": "2026-11-23",
            "damage_description": "Three coffee pallets arrived soaked; the bags are wet and the beans ruined.",
            "damaged_items": ["Coffee pallet", "Coffee pallet", "Coffee pallet"],
            "claimed_amount_usd": None,
            "photos_attached": True,
            "noted_on_receipt": False,
            "language": "en",
        },
    ),
    "claim-03": (
        "claim",
        "ok",
        {
            "claimant_company": "Hill Country Cafe",
            "contact_name": "Marta Lopez",
            "contact_email": "marta@hillcountrycafe.com",
            "shipment_id": "SH-0006021",
            "delivered_date": "2026-11-24",
            "damage_description": "One box of espresso machine parts arrived open with two parts missing; another box has a broken lid.",
            "damaged_items": ["Box of espresso machine parts", "Box with broken lid"],
            "claimed_amount_usd": 385,
            "photos_attached": True,
            "noted_on_receipt": True,
            "language": "es",
        },
    ),
    "claim-04": (
        "claim",
        "ok",
        {
            "claimant_company": "Sabine Appliances",
            "contact_name": "Ivan Patel",
            "contact_email": "ivan.patel@sabineappliances.com",
            "shipment_id": "SH-0005521",
            "delivered_date": "2026-11-25",
            "damage_description": "One of three refrigerators has a dented door and a cracked shelf.",
            "damaged_items": ["Refrigerator"],
            "claimed_amount_usd": 680,
            "photos_attached": False,
            "noted_on_receipt": False,
            "language": "en",
        },
    ),
    "claim-05": (
        "claim",
        "review",
        {
            "claimant_company": "Texoma Toys",
            "contact_name": "Gus Lee",
            "contact_email": "gus@texomatoys.com",
            "shipment_id": None,
            "delivered_date": None,
            "damage_description": "Two boxes of kites arrived with all frames snapped.",
            "damaged_items": ["Box of kites", "Box of kites"],
            "claimed_amount_usd": None,
            "photos_attached": True,
            "noted_on_receipt": None,
            "language": "en",
        },
    ),
    "claim-06": (
        "claim",
        "ok",
        {
            "claimant_company": "Llano Paper",
            "contact_name": "Priya Khan",
            "contact_email": "priya.khan@llanopaper.com",
            "shipment_id": "SH-0001120",
            "delivered_date": "2026-11-27",
            "damage_description": "Three of ten cartons were torn and about 25 books have water-stained covers.",
            "damaged_items": ["Carton of books", "Carton of books", "Carton of books"],
            "claimed_amount_usd": 212.00,
            "photos_attached": True,
            "noted_on_receipt": True,
            "language": "en",
        },
    ),
}

out = Path(__file__).resolve().parents[1] / "data" / "labels"
out.mkdir(parents=True, exist_ok=True)
for doc, (kind, outcome, expected) in LABELS.items():
    (out / f"{doc}.json").write_text(
        json.dumps(
            {"doc": f"{doc}.txt", "kind": kind, "outcome": outcome, "expected": expected},
            indent=1,
            ensure_ascii=False,
        )
    )
print(f"{len(LABELS)} labels -> {out}")
