# ruff: noqa: E501  (a data file)
"""Writes data/questions.jsonl. Relevance is labelled by (document id, section heading),
not by chunk, so the labels survive every change to the chunker.

kind:
  lookup        wording close to the document
  paraphrase    the customer's words, not the document's (lexical search struggles)
  multi         needs two sections
  unanswerable  not in the knowledge base: the right answer is "I don't know"
  stale         a superseded document also matches; only the current one is right
audience: who may ask it (internal questions need internal documents)
"""

import json
from pathlib import Path

Q = [
    (
        "How many days do I have to file a damage claim?",
        [("claims-2026", "Deadlines")],
        "9 calendar days from delivery.",
        "public",
        "stale",
    ),
    (
        "What is ShipFast's liability limit per pound?",
        [("claims-2026", "Liability limits")],
        "$2.50 per pound, up to $25,000 per shipment, unless declared-value coverage was bought.",
        "public",
        "stale",
    ),
    (
        "How long does the claims team take to decide a claim?",
        [("claims-2026", "How claims are decided")],
        "5 business days from a complete claim.",
        "public",
        "stale",
    ),
    (
        "What should a claim include?",
        [("claims-2026", "What to include")],
        "Shipment or BOL number, photos of goods and packaging, delivery receipt, proof of value, amount in USD.",
        "public",
        "lookup",
    ),
    (
        "Can a freight broker file a claim for us?",
        [("claims-2026", "Who can file a claim")],
        "Only with written authorisation from the shipper or consignee.",
        "public",
        "lookup",
    ),
    (
        "We found broken items after the driver left. What now?",
        [("claims-2026", "Deadlines")],
        "Report concealed damage within 5 calendar days, with photos before moving or unpacking further.",
        "public",
        "paraphrase",
    ),
    (
        "How much does declared-value coverage cost?",
        [("claims-2026", "Liability limits")],
        "1.5% of the declared value, up to $250,000.",
        "public",
        "lookup",
    ),
    (
        "Does ShipFast pay for produce that rots in transit?",
        [("claims-2026", "Claims we do not pay")],
        "No: inherent vice is not covered.",
        "public",
        "paraphrase",
    ),
    (
        "My shipment was 4 days late. Do I get anything back?",
        [("late-delivery", "Automatic credits")],
        "A 10% credit on the freight charge, applied automatically.",
        "public",
        "paraphrase",
    ),
    (
        "Is a delay caused by a closed dock counted as late?",
        [("late-delivery", "When a shipment counts as late")],
        "No: customer-caused delays don't count.",
        "public",
        "lookup",
    ),
    (
        "What do I get if a guaranteed Express shipment is late?",
        [("late-delivery", "Guaranteed service"), ("shipfast-express", "Guaranteed option")],
        "A full refund of the freight charge.",
        "public",
        "multi",
    ),
    (
        "How much does it cost to send a shipment to a different address in the same city?",
        [("address-changes", "Before the shipment is out for delivery")],
        "$35 for a redirect within the same metro area.",
        "public",
        "paraphrase",
    ),
    (
        "Can I change the address once the truck is on its way to deliver?",
        [("address-changes", "Once out for delivery")],
        "No; once out for delivery the address can't change.",
        "public",
        "paraphrase",
    ),
    (
        "How much notice do you need for a pickup?",
        [("pickups", "Scheduling")],
        "24 hours; requests by 2 p.m. are picked up the next business day.",
        "public",
        "lookup",
    ),
    (
        "Your driver never came to collect our pallets. Will we be charged?",
        [("pickups", "Missed pickups")],
        "No pickup fee, and pickup first thing the next business day.",
        "public",
        "paraphrase",
    ),
    (
        "What is the dry-run fee?",
        [("pickups", "Missed pickups")],
        "$50 if the customer isn't ready when the driver arrives.",
        "public",
        "lookup",
    ),
    (
        "How long do I have to dispute an invoice?",
        [("billing-disputes", "Disputing a charge")],
        "60 days from the invoice date.",
        "public",
        "lookup",
    ),
    (
        "Why did the fuel surcharge change this week?",
        [("billing-disputes", "Fuel surcharge")],
        "It follows the EIA weekly diesel price.",
        "public",
        "paraphrase",
    ),
    (
        "Can I ship paint with ShipFast Express?",
        [("hazmat", "What we accept"), ("shipfast-express", "Limits")],
        "No: Express accepts no hazardous materials; Ground does for class 3.",
        "public",
        "multi",
    ),
    (
        "What must the BOL show for hazardous items?",
        [("hazmat", "Paperwork")],
        "UN number, proper shipping name, class, packing group and a 24-hour emergency contact.",
        "public",
        "lookup",
    ),
    (
        "What's the heaviest pallet ShipFast Ground will take?",
        [("shipfast-ground", "Limits")],
        "2,500 lb per pallet.",
        "public",
        "paraphrase",
    ),
    (
        "How much is a liftgate?",
        [("shipfast-ground", "Accessorials")],
        "$65 at pickup or delivery.",
        "public",
        "lookup",
    ),
    (
        "What paperwork do I need to ship to Monterrey?",
        [("cross-border", "Documents")],
        "Commercial invoice, bilingual BOL, customs brokers on both sides, and a Carta Porte with CFDI complement.",
        "public",
        "lookup",
    ),
    (
        "Do you deliver on Sundays?",
        [("faq", "Do you deliver on weekends?")],
        "No Sunday deliveries; Saturday in four metros for $95.",
        "public",
        "lookup",
    ),
    (
        "How long is proof of delivery available?",
        [("faq", "Can I get a copy of my proof of delivery?")],
        "18 months after delivery.",
        "public",
        "lookup",
    ),
    (
        "What do we pay Lone Star Freight per mile?",
        [("lone-star-freight", "Rates we pay")],
        "$1.85 per loaded mile, $350 minimum, plus fuel surcharge.",
        "internal",
        "lookup",
    ),
    (
        "When must a stuck exception be escalated to the regional manager?",
        [("exceptions", "After 72 hours")],
        "After 72 hours in exception.",
        "internal",
        "lookup",
    ),
    (
        "The truck showed up without the lift we booked. What should operations do?",
        [("liftgate", "Liftgate")],
        "Rebook for the next business day at no charge and waive the liftgate fee.",
        "internal",
        "paraphrase",
    ),
    (
        "Which claims need a freight inspection?",
        [("damage-inspection", "When an inspection is needed")],
        "Claims over $1,000, concealed damage, and receipts signed clean.",
        "internal",
        "lookup",
    ),
    ("Do you ship to Alaska?", [], "Not covered by the knowledge base.", "public", "unanswerable"),
    (
        "What is ShipFast's stock price?",
        [],
        "Not covered by the knowledge base.",
        "public",
        "unanswerable",
    ),
    (
        "Can I pay my invoice with bitcoin?",
        [],
        "Not covered by the knowledge base.",
        "public",
        "unanswerable",
    ),
]
out = Path(__file__).resolve().parents[1] / "data" / "questions.jsonl"
with out.open("w") as f:
    for i, (q, rel, ans, aud, kind) in enumerate(Q, start=1):
        f.write(
            json.dumps(
                {
                    "id": f"Q{i:02d}",
                    "question": q,
                    "relevant": [list(r) for r in rel],
                    "answer": ans,
                    "audience": aud,
                    "kind": kind,
                }
            )
            + "\n"
        )
print(len(Q), "questions ->", out)
