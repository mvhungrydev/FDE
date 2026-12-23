"""Tests for csvprof.profile (updated in Week 2). Run with: uv run pytest tests/test_profile.py"""

from datetime import date

import pytest

from csvprof.models import ColumnProfile, FileProfile
from csvprof.profile import is_null, parse_date, profile_column, profile_rows

# --- Week 1: is_null and parse_date (unchanged) ------------------------------------------


@pytest.mark.parametrize("value", ["", "   ", "NA", "n/a", "NULL", "None", "nan", "-"])
def test_null_tokens(value):
    assert is_null(value)


@pytest.mark.parametrize("value", ["0", "no", "Nancy", "--", "N.A."])
def test_not_null(value):
    assert not is_null(value)


@pytest.mark.parametrize("value", ["2026-03-14", "03/14/2026", "14-Mar-2026", "2026/03/14"])
def test_parse_date_formats(value):
    assert parse_date(value) == date(2026, 3, 14)


@pytest.mark.parametrize("value", ["2026-13-01", "02/30/2026", "soon", "", "14.03.2026"])
def test_parse_date_rejects(value):
    assert parse_date(value) is None


# --- Week 2, Stage 2: profile_column and profile_rows return dataclasses --------


def test_profile_counts_nulls_and_distinct():
    result = profile_column("city", ["Dallas", "dallas", "NA", "", "Dallas"])
    assert isinstance(result, ColumnProfile)
    assert result.name == "city"
    assert result.count == 5
    assert result.nulls == 2
    assert result.null_pct == 40.0
    assert result.distinct == 2  # "Dallas" and "dallas" are different values
    assert result.is_date is False
    assert result.bad_dates == ()


def test_profile_detects_date_column_and_bad_values():
    values = ["2026-01-05", "01/06/2026", "TBD", "n/a", "2026-02-30"]
    result = profile_column("signup_date", values)
    assert result.is_date is True
    assert result.bad_dates == ("TBD", "2026-02-30")


def test_profile_mostly_text_is_not_a_date_column():
    result = profile_column("notes", ["call back", "2026-01-05", "vip", "late payer"])
    assert result.is_date is False
    assert result.bad_dates == ()


def test_profile_all_null_column():
    result = profile_column("fax", ["", "NA", "null"])
    assert result.null_pct == 100.0
    assert result.distinct == 0
    assert result.is_date is False


def test_profile_empty_column():
    result = profile_column("anything", [])
    assert result.count == 0
    assert result.null_pct == 0.0


def test_profile_rows_keeps_column_order():
    headers = ["id", "name"]
    rows = [{"id": "1", "name": "Ana"}, {"id": "2", "name": ""}]
    report = profile_rows(headers, rows)
    assert isinstance(report, FileProfile)
    assert report.row_count == 2
    assert [column.name for column in report.columns] == ["id", "name"]
    assert report.column("name").nulls == 1
