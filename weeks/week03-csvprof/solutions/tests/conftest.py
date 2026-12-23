"""Shared fixtures: pytest finds this file automatically and offers its fixtures to every test."""

from collections.abc import Callable
from pathlib import Path

import pytest

from csvprof.models import Finding, Severity


@pytest.fixture
def write_csv(tmp_path: Path) -> Callable[[str], Path]:
    """A factory: call write_csv("a,b\\n1,2\\n") to get a path to that file."""

    def _write(text: str, name: str = "data.csv") -> Path:
        path = tmp_path / name
        path.write_text(text, encoding="utf-8")
        return path

    return _write


@pytest.fixture
def mixed_findings() -> list[Finding]:
    """Two errors, one warning and one info finding."""
    return [
        Finding("bad_dates", "joined", Severity.ERROR, "2 unparseable dates", (2, 4)),
        Finding("duplicate_key", "id", Severity.ERROR, "id=7 appears 2 times", (3, 9)),
        Finding("null_rate", "email", Severity.WARNING, "40.0% null (limit 20.0%)"),
        Finding("custom", None, Severity.INFO, "for your information"),
    ]
