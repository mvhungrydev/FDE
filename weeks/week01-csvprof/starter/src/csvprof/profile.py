"""Work out what is wrong with each column of a CSV file."""

from datetime import date, datetime  # noqa: F401  (you will need both)

NULL_TOKENS = frozenset({"", "na", "n/a", "null", "none", "nan", "-"})
DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%d-%b-%Y", "%Y/%m/%d")
DATE_THRESHOLD = 0.5


def is_null(value: str) -> bool:
    """True if the value is one of the ways people write "no value".

    TODO (Stage 4): compare the stripped, lower-cased value with NULL_TOKENS.
    """
    raise NotImplementedError


def parse_date(value: str) -> date | None:
    """Parse a date in any of DATE_FORMATS, or return None.

    TODO (Stage 4): try datetime.strptime(text, fmt) for each format and
    return .date() on the first success. strptime raises ValueError on a miss.
    """
    raise NotImplementedError


def profile_column(name: str, values: list[str]) -> dict:
    """Summarise one column.

    TODO (Stage 5): return a dict with exactly these keys:
      name       the column name
      count      how many values there are, nulls included
      nulls      how many values are null (use is_null)
      null_pct   nulls as a percentage of count, rounded to 1 decimal
                 (0.0 when the column is empty)
      distinct   how many different non-null values there are
      is_date    True if at least DATE_THRESHOLD of the non-null values
                 parse as dates (False when there are no non-null values)
      bad_dates  if is_date: the non-null values that did NOT parse, in
                 order; otherwise an empty list
    """
    raise NotImplementedError


def profile_rows(headers: list[str], rows: list[dict[str, str]]) -> dict:
    """Profile every column, keeping the file's column order.

    TODO (Stage 5): return {"row_count": ..., "columns": [...]} where columns
    holds one profile_column result per header, in header order.
    """
    raise NotImplementedError
