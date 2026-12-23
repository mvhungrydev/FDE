"""Parse numbers the way people actually type them into spreadsheets."""

import re
from decimal import Decimal, InvalidOperation

from csvprof.profile import is_null

CURRENCY_SYMBOLS = "$€£"
_DIGITS_AND_SEPARATORS = re.compile(r"\d[\d.,]*")


def parse_number(text: str) -> Decimal | None:
    """Parse a number written in US or European style.

    Accepts:
      1250   1250.5   1,250.50 (US)   1.250,50 (EU)   $1,250.50   €1.250,50
      -45    (45.00), which accountants use to mean -45
    Surrounding spaces are ignored. Null tokens ("", "NA", "-", ...) give None.
    Anything else raises ValueError.

    Telling US from EU style:
      - If both "." and "," appear, whichever comes LAST is the decimal point.
      - If only one kind appears more than once, it separates thousands.
      - A single "," followed by exactly three digits separates thousands
        (1,250 is one thousand two hundred fifty). Any other single ","
        is a decimal comma (12,5 is twelve and a half).
      - A single "." is always a decimal point.
    """
    if is_null(text):
        return None
    cleaned = text.strip()

    negative = False
    if cleaned.startswith("(") and cleaned.endswith(")"):
        negative = True
        cleaned = cleaned[1:-1].strip()
    if cleaned.startswith("-"):
        negative = not negative
        cleaned = cleaned[1:].strip()
    cleaned = cleaned.lstrip(CURRENCY_SYMBOLS).strip()

    if not _DIGITS_AND_SEPARATORS.fullmatch(cleaned):
        raise ValueError(f"not a number: {text!r}")

    normalised = _normalise_separators(cleaned)
    try:
        value = Decimal(normalised)
    except InvalidOperation as exc:
        raise ValueError(f"not a number: {text!r}") from exc
    return -value if negative else value


def _normalise_separators(digits: str) -> str:
    """Rewrite a digit string so that "." is the only, decimal, separator."""
    has_dot, has_comma = "." in digits, "," in digits
    if has_dot and has_comma:
        if digits.rfind(",") > digits.rfind("."):
            return digits.replace(".", "").replace(",", ".")
        return digits.replace(",", "")
    if has_comma:
        if digits.count(",") > 1:
            return digits.replace(",", "")
        whole, fraction = digits.split(",")
        if len(fraction) == 3:
            return whole + fraction
        return f"{whole}.{fraction}"
    if digits.count(".") > 1:
        return digits.replace(".", "")
    return digits
