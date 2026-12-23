"""Work out what is wrong with each column of a CSV file."""

from datetime import date, datetime

NULL_TOKENS = frozenset({"", "na", "n/a", "null", "none", "nan", "-"})
DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%d-%b-%Y", "%Y/%m/%d")
DATE_THRESHOLD = 0.5


def is_null(value: str) -> bool:
    """True if the value is one of the ways people write "no value"."""
    return value.strip().lower() in NULL_TOKENS


def parse_date(value: str) -> date | None:
    """Parse a date in any of DATE_FORMATS, or return None."""
    text = value.strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def profile_column(name: str, values: list[str]) -> dict:
    """Summarise one column: counts, nulls, distinct values and bad dates."""
    present = [value for value in values if not is_null(value)]
    parsed = [parse_date(value) for value in present]
    date_hits = sum(result is not None for result in parsed)
    is_date = bool(present) and date_hits / len(present) >= DATE_THRESHOLD
    bad_dates = (
        [value for value, result in zip(present, parsed, strict=True) if result is None]
        if is_date
        else []
    )
    total = len(values)
    nulls = total - len(present)
    return {
        "name": name,
        "count": total,
        "nulls": nulls,
        "null_pct": round(100 * nulls / total, 1) if total else 0.0,
        "distinct": len(set(present)),
        "is_date": is_date,
        "bad_dates": bad_dates,
    }


def profile_rows(headers: list[str], rows: list[dict[str, str]]) -> dict:
    """Profile every column, keeping the file's column order."""
    return {
        "row_count": len(rows),
        "columns": [profile_column(header, [row[header] for row in rows]) for header in headers],
    }
