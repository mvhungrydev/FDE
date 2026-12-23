"""Checks that depend on today's date."""

from dataclasses import dataclass
from datetime import date

from csvprof.models import FileProfile, Finding, Severity
from csvprof.profile import is_null, parse_date


@dataclass(frozen=True)
class FutureDateCheck:
    """Flag dates after `today` in every date column.

    `today` is a field, not a call to date.today() inside run(). That makes the
    check deterministic: a test can say what "today" is.
    """

    today: date
    name: str = "future_dates"

    def run(
        self, headers: list[str], rows: list[dict[str, str]], profile: FileProfile
    ) -> list[Finding]:
        findings = []
        for column in profile.columns:
            if not column.is_date:
                continue
            future = tuple(
                number
                for number, row in enumerate(rows, start=1)
                if not is_null(row[column.name])
                and (parsed := parse_date(row[column.name])) is not None
                and parsed > self.today
            )
            if future:
                findings.append(
                    Finding(
                        check=self.name,
                        column=column.name,
                        severity=Severity.WARNING,
                        message=f"{len(future)} date(s) after {self.today.isoformat()}",
                        rows=future,
                    )
                )
        return findings
