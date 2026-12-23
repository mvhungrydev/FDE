"""Pluggable data-quality checks.

Any object with a ``name`` and a ``run`` method that matches ``Check`` can be
used as a check. Nothing has to inherit from anything.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

from csvprof.models import FileProfile, Finding, Severity
from csvprof.profile import is_null

Rows = list[dict[str, str]]


class Check(Protocol):
    """The shape every check must have."""

    @property
    def name(self) -> str: ...

    def run(self, headers: list[str], rows: Rows, profile: FileProfile) -> list[Finding]: ...


@dataclass(frozen=True)
class NullRateCheck:
    """Warn about columns whose null percentage is above a limit."""

    max_null_pct: float = 20.0
    name: str = "null_rate"

    def run(self, headers: list[str], rows: Rows, profile: FileProfile) -> list[Finding]:
        return [
            Finding(
                check=self.name,
                column=column.name,
                severity=Severity.WARNING,
                message=f"{column.null_pct}% null (limit {self.max_null_pct}%)",
            )
            for column in profile.columns
            if column.null_pct > self.max_null_pct
        ]


@dataclass(frozen=True)
class BadDateCheck:
    """Flag date columns that contain values which are not real dates."""

    name: str = "bad_dates"

    def run(self, headers: list[str], rows: Rows, profile: FileProfile) -> list[Finding]:
        findings = []
        for column in profile.columns:
            if not column.bad_dates:
                continue
            bad = set(column.bad_dates)
            row_numbers = tuple(
                number for number, row in enumerate(rows, start=1) if row[column.name] in bad
            )
            findings.append(
                Finding(
                    check=self.name,
                    column=column.name,
                    severity=Severity.ERROR,
                    message=f"{len(row_numbers)} unparseable dates: {', '.join(column.bad_dates)}",
                    rows=row_numbers,
                )
            )
        return findings


@dataclass(frozen=True)
class DuplicateKeyCheck:
    """Flag key values that appear on more than one row."""

    key: str
    name: str = "duplicate_key"

    def run(self, headers: list[str], rows: Rows, profile: FileProfile) -> list[Finding]:
        if self.key not in headers:
            return [
                Finding(self.name, self.key, Severity.ERROR, f"key column {self.key!r} not found")
            ]
        seen: dict[str, list[int]] = defaultdict(list)
        for number, row in enumerate(rows, start=1):
            value = row[self.key]
            if not is_null(value):
                seen[value].append(number)
        return [
            Finding(
                check=self.name,
                column=self.key,
                severity=Severity.ERROR,
                message=f"{self.key}={value} appears {len(numbers)} times",
                rows=tuple(numbers),
            )
            for value, numbers in seen.items()
            if len(numbers) > 1
        ]


def run_checks(
    checks: Iterable[Check], headers: list[str], rows: Rows, profile: FileProfile
) -> list[Finding]:
    """Run every check and return all findings, most severe first."""
    findings = [finding for check in checks for finding in check.run(headers, rows, profile)]
    return sorted(findings, key=lambda f: (-f.severity.rank, f.column or "", f.check))
