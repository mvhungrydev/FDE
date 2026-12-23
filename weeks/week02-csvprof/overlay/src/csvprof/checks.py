"""Pluggable data-quality checks.

Any object with a ``name`` and a ``run`` method that matches ``Check`` can be
used as a check. Nothing has to inherit from anything.
"""

from collections import defaultdict  # noqa: F401  (useful for DuplicateKeyCheck)
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

from csvprof.models import FileProfile, Finding, Severity  # noqa: F401
from csvprof.profile import is_null  # noqa: F401

Rows = list[dict[str, str]]


class Check(Protocol):
    """The shape every check must have. (Provided: read it, don't change it.)"""

    @property
    def name(self) -> str: ...

    def run(self, headers: list[str], rows: Rows, profile: FileProfile) -> list[Finding]: ...


@dataclass(frozen=True)
class NullRateCheck:
    """Warn about columns whose null percentage is above a limit.

    TODO (Stage 3):
      fields: max_null_pct: float = 20.0, then name: str = "null_rate"
      run(): one WARNING Finding per column whose null_pct is ABOVE the limit
             (equal is fine), message like "27.3% null (limit 25.0%)".
    """

    def run(self, headers: list[str], rows: Rows, profile: FileProfile) -> list[Finding]:
        raise NotImplementedError


@dataclass(frozen=True)
class BadDateCheck:
    """Flag date columns that contain values which are not real dates.

    TODO (Stage 3):
      field: name: str = "bad_dates"
      run(): one ERROR Finding per column whose profile has bad_dates.
             rows = the data row numbers (counting from 1) whose value in
             that column is one of the bad dates. Mention the bad values in
             the message.
    """

    def run(self, headers: list[str], rows: Rows, profile: FileProfile) -> list[Finding]:
        raise NotImplementedError


@dataclass(frozen=True)
class DuplicateKeyCheck:
    """Flag key values that appear on more than one row.

    TODO (Stage 3):
      fields: key: str, then name: str = "duplicate_key"
      run():
        - if key is not in headers: a single ERROR Finding saying it was
          "not found"
        - otherwise one ERROR Finding per non-null value that appears on more
          than one row, message like "customer_id=1009 appears 2 times",
          rows = the row numbers where it appears
    """

    def run(self, headers: list[str], rows: Rows, profile: FileProfile) -> list[Finding]:
        raise NotImplementedError


def run_checks(
    checks: Iterable[Check], headers: list[str], rows: Rows, profile: FileProfile
) -> list[Finding]:
    """Run every check and return all findings, most severe first.

    TODO (Stage 3): collect every check's findings into one list, then sort
    by severity rank (highest first), then column name, then check name.
    """
    raise NotImplementedError
