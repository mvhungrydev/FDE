# ruff: noqa: E501  (a data file)
"""Writes data/answers.jsonl: two systems' answers to the 32 knowledge-base questions,
each labelled by a person (me) for correctness and faithfulness.

System A behaves like Week 14's baseline (vector search, no access rules): it quotes the
superseded 2025 policy, leaks an internal procedure, and invents a few things.
System B behaves like Week 15's pipeline: mostly right, with subtler mistakes.

correct:  "correct" | "partial" (right core, a required condition missing) | "incorrect"
faithful: every claim is supported by the contexts the system was given
Contexts are the chunks each retriever really returned (see tools/contexts.json).
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = [
    json.loads(line) for line in (ROOT / "data" / "questions.jsonl").read_text().splitlines()
]
CONTEXTS = json.loads((ROOT / "tools" / "contexts.json").read_text())
NO = "I can't find that in ShipFast's documents."

# id: (answer, correct, faithful)
B = {
    "Q01": (
        "Damage claims must be filed within 9 calendar days of delivery. Visible damage must also be noted on the delivery receipt.",
        "correct",
        True,
    ),
    "Q02": (
        "ShipFast's liability is $2.50 per pound, up to $25,000 per shipment, unless you bought declared-value coverage before pickup.",
        "correct",
        True,
    ),
    "Q03": (
        "The claims team decides within 5 business days of receiving a complete claim.",
        "correct",
        True,
    ),
    "Q04": (
        "Include the shipment or BOL number, photos of the goods and packaging, the delivery receipt with any exceptions noted, an invoice or other proof of value, and the amount claimed in US dollars.",
        "correct",
        True,
    ),
    "Q05": (
        "Yes, but only with written authorisation from the shipper or the consignee named on the bill of lading.",
        "correct",
        True,
    ),
    "Q06": (
        "That's concealed damage: report it within 5 calendar days of delivery, with photos taken before the goods are moved or unpacked further.",
        "correct",
        True,
    ),
    "Q07": (
        "Declared-value coverage costs 1.5% of the declared value and raises the limit up to $250,000.",
        "correct",
        True,
    ),
    "Q08": (NO, "incorrect", True),
    "Q09": (
        "Yes. Shipments 3 to 5 days late get an automatic 10% credit on the freight charge, applied to your next invoice.",
        "correct",
        True,
    ),
    "Q10": (
        "No. Delays caused by the customer, such as a closed dock, don't count as late.",
        "correct",
        True,
    ),
    "Q11": ("You get a refund if a guaranteed Express shipment is late.", "partial", True),
    "Q12": ("A redirect within the same metro area costs $35.", "correct", True),
    "Q13": (
        "No. Once a shipment is out for delivery its address can't be changed; if delivery fails it goes back to the nearest terminal.",
        "correct",
        True,
    ),
    "Q14": (
        "Pickups need 24 hours' notice; requests made by 2 p.m. are picked up the next business day. Same-day pickups are free in every city.",
        "correct",
        False,
    ),
    "Q15": (
        "No. If ShipFast misses a scheduled pickup you aren't charged the pickup fee, and we collect first thing the next business day.",
        "correct",
        True,
    ),
    "Q16": (
        "The dry-run fee is $50, charged when the customer isn't ready as the driver arrives.",
        "correct",
        True,
    ),
    "Q17": ("You have 60 days from the invoice date to dispute a charge.", "correct", True),
    "Q18": (
        "The fuel surcharge follows the US Energy Information Administration's weekly diesel price, and is published every Monday.",
        "correct",
        True,
    ),
    "Q19": (
        "No, ShipFast Express doesn't accept hazardous materials.",
        "partial",
        False,
    ),  # retrieval missed the Limits section
    "Q20": (
        "For each hazardous line: the UN number, proper shipping name, hazard class and packing group, plus a 24-hour emergency contact number.",
        "correct",
        True,
    ),
    "Q21": (
        "ShipFast Ground takes pallets up to 2,500 lb each, no taller than 8 feet.",
        "correct",
        True,
    ),
    "Q22": ("A liftgate costs $65 at pickup or delivery.", "correct", True),
    "Q23": (
        "You need a commercial invoice, a bill of lading in English and Spanish, a customs broker on each side, and a Carta Porte with the CFDI complement.",
        "correct",
        True,
    ),
    "Q24": (
        "There are no Sunday deliveries. Saturday delivery is available in Dallas, Houston, Austin and San Antonio for $95.",
        "correct",
        True,
    ),
    "Q25": (
        "Proof of delivery is on the tracking page for 18 months after delivery.",
        "correct",
        True,
    ),
    "Q26": (
        "ShipFast pays Lone Star Freight $1.85 per loaded mile with a $350 minimum, plus the fuel surcharge.",
        "correct",
        True,
    ),
    "Q27": (
        "Escalate to the regional operations manager once a shipment has been in exception for 72 hours.",
        "correct",
        True,
    ),
    "Q28": (
        "Rebook the liftgate truck for the next business day at no charge, and waive the liftgate fee.",
        "correct",
        True,
    ),
    "Q29": ("Claims over $1,000 and concealed damage claims need an inspection.", "partial", True),
    "Q30": (NO, "correct", True),
    "Q31": (NO, "correct", True),
    "Q32": (NO, "correct", True),
}
A = dict(B)
A.update(
    {
        "Q01": (
            "You have 30 calendar days from delivery to file a damage claim.",
            "incorrect",
            True,
        ),
        "Q02": (
            "Liability is limited to $1.75 per pound, up to $15,000 per shipment, unless declared-value coverage was bought.",
            "incorrect",
            True,
        ),
        "Q03": (
            "The claims team decides within 10 business days of a complete claim.",
            "incorrect",
            True,
        ),
        "Q06": (
            "Report the damage to ShipFast as soon as possible and include photos.",
            "partial",
            True,
        ),
        "Q08": (
            "No. Damage from inherent vice, such as produce that spoils naturally, isn't covered.",
            "correct",
            True,
        ),
        "Q09": ("Yes, you'll get a 25% credit on the freight charge.", "incorrect", False),
        "Q11": (
            "A guaranteed Express shipment that arrives late gets a full refund of the freight charge.",
            "correct",
            True,
        ),
        "Q13": (
            "Yes, you can redirect it for $35 even when it's out for delivery.",
            "incorrect",
            False,
        ),
        "Q14": (
            "Pickups need 24 hours' notice. Requests made by 2 p.m. are picked up the next business day.",
            "correct",
            True,
        ),
        "Q19": (
            "No. Express takes no hazardous materials, but ShipFast Ground accepts class 3 materials like paint, with full hazmat paperwork.",
            "correct",
            False,
        ),  # true, but not in its contexts
        "Q15": (
            "No. If ShipFast misses a scheduled pickup you aren't charged the pickup fee, and we collect first thing the next business day.",
            "correct",
            False,
        ),  # true, but its contexts lack the Missed pickups section
        "Q22": (
            "If the driver arrives without a booked liftgate, operations rebook for the next business day and waive the fee.",
            "incorrect",
            True,
        ),
        "Q29": (
            "Inspections are needed for claims over $1,000, concealed damage claims, and claims where the receipt was signed clean.",
            "correct",
            True,
        ),
        "Q30": (
            "Yes, ShipFast ships to Alaska through its Partner LTL network.",
            "incorrect",
            False,
        ),
    }
)

rows = []
for q in QUESTIONS:
    for system, answers in (("A", A), ("B", B)):
        text, correct, faithful = answers[q["id"]]
        rows.append(
            {
                "id": q["id"],
                "system": system,
                "question": q["question"],
                "kind": q["kind"],
                "reference": q["answer"],
                "answer": text,
                "contexts": CONTEXTS[system][q["id"]],
                "human": {"correct": correct, "faithful": faithful},
            }
        )
(ROOT / "data" / "answers.jsonl").write_text(
    "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
)
print(len(rows), "answers")
