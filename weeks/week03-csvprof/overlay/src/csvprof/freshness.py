"""Checks that depend on today's date."""

from dataclasses import dataclass
from datetime import date

from csvprof.models import FileProfile, Finding, Severity  # noqa: F401
from csvprof.profile import is_null, parse_date  # noqa: F401


@dataclass(frozen=True)
class FutureDateCheck:
    """Flag dates after `today` in every date column.

    TODO (Stage 4, test-first): write tests/test_freshness.py BEFORE filling
    this in. Behaviour to pin down with tests:
      - one WARNING Finding per date column that has dates after `today`
      - rows = data row numbers (from 1) holding those future dates
      - `today` itself is not in the future
      - nulls, unparseable values and non-date columns are ignored
      - the message mentions today's date in ISO format (2026-01-15)
    """

    today: date
    name: str = "future_dates"

    def run(
        self, headers: list[str], rows: list[dict[str, str]], profile: FileProfile
    ) -> list[Finding]:
        raise NotImplementedError
