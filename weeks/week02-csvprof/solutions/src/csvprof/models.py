"""The data shapes csvprof passes around."""

from dataclasses import asdict, dataclass
from enum import StrEnum


class Severity(StrEnum):
    """How bad a finding is. Members are listed from least to most severe."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"

    @property
    def rank(self) -> int:
        """0 for INFO, 1 for WARNING, 2 for ERROR: lets you compare severities."""
        return list(Severity).index(self)


@dataclass(frozen=True)
class Finding:
    """One problem a check found."""

    check: str
    column: str | None
    severity: Severity
    message: str
    rows: tuple[int, ...] = ()

    def to_dict(self) -> dict:
        data = asdict(self)
        data["rows"] = list(self.rows)
        return data


@dataclass(frozen=True)
class ColumnProfile:
    """Summary of one column."""

    name: str
    count: int
    nulls: int
    distinct: int
    is_date: bool
    bad_dates: tuple[str, ...] = ()

    @property
    def null_pct(self) -> float:
        return round(100 * self.nulls / self.count, 1) if self.count else 0.0

    def to_dict(self) -> dict:
        data = asdict(self)
        data["null_pct"] = self.null_pct
        data["bad_dates"] = list(self.bad_dates)
        return data


@dataclass(frozen=True)
class FileProfile:
    """Summary of a whole file."""

    row_count: int
    columns: tuple[ColumnProfile, ...]

    def column(self, name: str) -> ColumnProfile:
        """Return the profile for one column, or raise KeyError."""
        for column in self.columns:
            if column.name == name:
                return column
        raise KeyError(name)

    def to_dict(self) -> dict:
        return {"row_count": self.row_count, "columns": [c.to_dict() for c in self.columns]}
