"""Read CSV files whose encoding and delimiter you don't know in advance."""

import csv  # noqa: F401  (you will need this)
import io  # noqa: F401  (you will need this)
from pathlib import Path

CANDIDATE_DELIMITERS = ",;\t|"


def detect_encoding(raw: bytes) -> str:
    """Return the name of the first encoding that decodes ``raw`` cleanly.

    TODO (Stage 2):
      1. Try "utf-8-sig", then "cp1252", in that order.
      2. Return the first one where raw.decode(name) does not raise
         UnicodeDecodeError.
      3. If neither works, return "latin-1" (it can decode any byte).
    """
    raise NotImplementedError


def detect_delimiter(sample: str) -> str:
    """Guess the delimiter from a sample of the file, falling back to a comma.

    TODO (Stage 2):
      - Use csv.Sniffer().sniff(sample, delimiters=CANDIDATE_DELIMITERS).
      - Sniffer raises csv.Error when it can't decide: return "," then.
    """
    raise NotImplementedError


def read_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    """Read a CSV file into (headers, rows).

    TODO (Stage 3):
      1. Read the file as bytes and decode it with detect_encoding.
      2. Detect the delimiter from the first 4096 characters.
      3. Build a csv.reader over io.StringIO(text, newline="").
      4. The first record is the headers: strip whitespace from each.
      5. For every other record:
           - skip it if every cell is blank
           - strip whitespace from each value
           - pad short rows with "" so every header has a value
           - turn it into a dict of header -> value
      6. Return (headers, rows).
    """
    raise NotImplementedError
