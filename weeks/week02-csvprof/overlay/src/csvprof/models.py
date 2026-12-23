"""The data shapes csvprof passes around."""

from dataclasses import asdict, dataclass  # noqa: F401  (you will need asdict)
from enum import StrEnum


class Severity(StrEnum):
    """How bad a finding is.

    TODO (Stage 1):
      - Three members, from least to most severe:
        INFO = "info", WARNING = "warning", ERROR = "error"
      - A read-only property `rank` that returns 0 for INFO, 1 for WARNING
        and 2 for ERROR. (Hint: members iterate in the order you define them.)
    """


@dataclass(frozen=True)
class Finding:
    """One problem a check found.

    TODO (Stage 1): fields, in this order:
      check: str              the check's name, e.g. "null_rate"
      column: str | None      the column it is about, if any
      severity: Severity
      message: str            one human-readable sentence
      rows: tuple[int, ...]   data row numbers involved, default ()

    Then add to_dict(self) -> dict: asdict(self), but with rows as a list
    (JSON has no tuples).
    """


@dataclass(frozen=True)
class ColumnProfile:
    """Summary of one column.

    TODO (Stage 2): fields name: str, count: int, nulls: int, distinct: int,
    is_date: bool, bad_dates: tuple[str, ...] = ().

    - null_pct is NOT a field: make it a @property computed from count and
      nulls, rounded to 1 decimal place, 0.0 when count is 0.
    - to_dict(self) -> dict: asdict(self) plus "null_pct", with bad_dates
      as a list.
    """


@dataclass(frozen=True)
class FileProfile:
    """Summary of a whole file.

    TODO (Stage 2): fields row_count: int and columns: tuple[ColumnProfile, ...].

    - column(self, name) -> ColumnProfile: the column with that name,
      or raise KeyError(name).
    - to_dict(self) -> dict: {"row_count": ..., "columns": [each to_dict()]}.
    """
