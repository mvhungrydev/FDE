"""Is each critical value actually in the document? A cheap hallucination check.

Schema-valid JSON can still contain an invented shipment id. For the fields where a
wrong value is expensive (ids, emails, money, postcodes), check that the value, or
its digits, literally appears in the source text. This catches *invented* values.
It cannot catch a *wrong choice* between two values that are both in the document;
only evals and human review catch those.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel

CHECKED = {
    "bol": [
        "bol_number",
        "pro_number",
        "shipper.postal_code",
        "consignee.postal_code",
        "items.un_number",
    ],
    "claim": ["shipment_id", "contact_email", "claimed_amount_usd"],
}


def _values(data: Any, path: list[str]) -> list[Any]:
    """All values at a dotted path, stepping into lists: items.un_number -> each item's."""
    if not path:
        return [data]
    if isinstance(data, list):
        return [v for element in data for v in _values(element, path)]
    if isinstance(data, dict) and path[0] in data:
        return _values(data[path[0]], path[1:])
    return []


def _digits(text: str) -> str:
    return re.sub(r"\D", "", text)


def found_in(value: Any, text: str) -> bool:
    if isinstance(value, bool) or value is None:
        return True
    if isinstance(value, int | float):
        # 1240.5 must match "$1,240.50"; 385 must match "385 dólares"
        cents = f"{value:.2f}"
        whole = cents[:-3] if cents.endswith(".00") else None
        digits = _digits(text)
        return _digits(cents) in digits or (whole is not None and whole in digits)

    def fold(s: str) -> str:
        return s.lower().replace("o", "0").replace("l", "1").replace("i", "1")

    return fold(str(value)) in fold(text)


def ungrounded_fields(kind: str, value: BaseModel, text: str) -> list[str]:
    data = value.model_dump(mode="json")
    missing = []
    for dotted in CHECKED[kind]:
        for v in _values(data, dotted.split(".")):
            if v is not None and not found_in(v, text):
                missing.append(f"{dotted}={v}")
    return missing
