"""Tests for csvprof.freshness, written test-first in Week 3."""

from datetime import date

from csvprof.freshness import FutureDateCheck
from csvprof.models import Severity
from csvprof.profile import profile_rows

TODAY = date(2026, 1, 15)


def run(headers, rows, today=TODAY):
    return FutureDateCheck(today=today).run(headers, rows, profile_rows(headers, rows))


def test_no_future_dates_no_findings():
    rows = [{"joined": "2026-01-14"}, {"joined": "2026-01-15"}]  # today itself is fine
    assert run(["joined"], rows) == []


def test_future_dates_are_warnings_with_row_numbers():
    rows = [{"joined": "2026-01-14"}, {"joined": "2026-01-16"}, {"joined": "02/01/2026"}]
    [finding] = run(["joined"], rows)
    assert finding.severity is Severity.WARNING
    assert finding.column == "joined"
    assert finding.rows == (2, 3)
    assert "2026-01-15" in finding.message


def test_nulls_and_bad_dates_are_ignored():
    rows = [{"joined": "2026-01-01"}, {"joined": ""}, {"joined": "TBD"}, {"joined": "2026-01-02"}]
    assert run(["joined"], rows) == []


def test_text_columns_are_ignored():
    rows = [{"note": "2099-01-01 or later"}, {"note": "call back"}]
    assert run(["note"], rows) == []


def test_same_data_different_today():
    rows = [{"joined": "2026-06-01"}, {"joined": "2026-07-01"}]
    assert run(["joined"], rows, today=date(2026, 12, 31)) == []
    assert run(["joined"], rows, today=date(2026, 6, 15))[0].rows == (2,)
