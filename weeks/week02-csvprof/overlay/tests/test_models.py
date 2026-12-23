"""Tests for csvprof.models. Run with: uv run pytest tests/test_models.py"""

import dataclasses

import pytest

from csvprof.models import ColumnProfile, FileProfile, Finding, Severity

# --- Stage 1: Severity and Finding -------------------------------------------


def test_severity_values_are_lowercase_strings():
    assert [s.value for s in Severity] == ["info", "warning", "error"]
    assert Severity("warning") is Severity.WARNING
    assert Severity.ERROR == "error"  # a StrEnum compares equal to its value


def test_severity_rank_orders_from_least_to_most_severe():
    assert Severity.INFO.rank < Severity.WARNING.rank < Severity.ERROR.rank


def test_unknown_severity_is_rejected():
    with pytest.raises(ValueError):
        Severity("fatal")


def test_finding_defaults_to_no_rows():
    finding = Finding("null_rate", "email", Severity.WARNING, "too many nulls")
    assert finding.rows == ()


def test_finding_is_frozen():
    finding = Finding("null_rate", "email", Severity.WARNING, "too many nulls")
    with pytest.raises(dataclasses.FrozenInstanceError):
        finding.message = "changed"


def test_finding_to_dict_is_json_friendly():
    finding = Finding("duplicate_key", "id", Severity.ERROR, "id=7 appears 2 times", (3, 9))
    assert finding.to_dict() == {
        "check": "duplicate_key",
        "column": "id",
        "severity": "error",
        "message": "id=7 appears 2 times",
        "rows": [3, 9],
    }


# --- Stage 2: ColumnProfile and FileProfile -----------------------------------


def test_null_pct_is_computed_not_stored():
    column = ColumnProfile(name="email", count=8, nulls=2, distinct=6, is_date=False)
    assert column.null_pct == 25.0
    assert "null_pct" not in {f.name for f in dataclasses.fields(ColumnProfile)}


def test_null_pct_of_empty_column_is_zero():
    assert ColumnProfile("x", 0, 0, 0, False).null_pct == 0.0


def test_column_to_dict_includes_null_pct_and_lists():
    column = ColumnProfile("joined", 4, 1, 3, True, ("TBD",))
    data = column.to_dict()
    assert data["null_pct"] == 25.0
    assert data["bad_dates"] == ["TBD"]


def test_file_profile_lookup_by_column_name():
    first = ColumnProfile("id", 2, 0, 2, False)
    second = ColumnProfile("name", 2, 1, 1, False)
    report = FileProfile(row_count=2, columns=(first, second))
    assert report.column("name") is second
    with pytest.raises(KeyError):
        report.column("missing")


def test_file_profile_to_dict():
    report = FileProfile(1, (ColumnProfile("id", 1, 0, 1, False),))
    assert report.to_dict() == {
        "row_count": 1,
        "columns": [
            {
                "name": "id",
                "count": 1,
                "nulls": 0,
                "distinct": 1,
                "is_date": False,
                "bad_dates": [],
                "null_pct": 0.0,
            }
        ],
    }
