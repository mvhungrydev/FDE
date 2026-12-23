"""Read CSV files whose encoding and delimiter you don't know in advance."""

import csv
import io
from pathlib import Path

CANDIDATE_DELIMITERS = ",;\t|"


def detect_encoding(raw: bytes) -> str:
    """Return the name of the first encoding that decodes ``raw`` cleanly.

    Order matters: utf-8-sig handles plain UTF-8 *and* UTF-8 with a byte-order
    mark. cp1252 is what Excel on Windows usually writes. latin-1 can decode any
    byte, so it is the last resort that never fails.
    """
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            raw.decode(encoding)
        except UnicodeDecodeError:
            continue
        return encoding
    return "latin-1"


def detect_delimiter(sample: str) -> str:
    """Guess the delimiter from a sample of the file, falling back to a comma."""
    try:
        return csv.Sniffer().sniff(sample, delimiters=CANDIDATE_DELIMITERS).delimiter
    except csv.Error:
        return ","


def read_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    """Read a CSV file into (headers, rows).

    Headers and values are stripped of surrounding whitespace, fully blank
    lines are skipped, and short rows are padded with empty strings.
    """
    raw = path.read_bytes()
    text = raw.decode(detect_encoding(raw))
    delimiter = detect_delimiter(text[:4096])
    records = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)

    headers = [header.strip() for header in next(records, [])]
    rows: list[dict[str, str]] = []
    for record in records:
        if not any(cell.strip() for cell in record):
            continue
        values = [cell.strip() for cell in record]
        values += [""] * (len(headers) - len(values))
        rows.append(dict(zip(headers, values[: len(headers)], strict=True)))
    return headers, rows
