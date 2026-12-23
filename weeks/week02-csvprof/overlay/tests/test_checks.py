"""Tests for csvprof.checks. Run with: uv run pytest tests/test_checks.py"""

from csvprof.checks import BadDateCheck, Check, DuplicateKeyCheck, NullRateCheck, run_checks
from csvprof.models import Finding, Severity
from csvprof.profile import profile_rows

HEADERS = ["id", "joined", "email"]
ROWS = [
    {"id": "1", "joined": "2026-01-05", "email": "a@example.com"},
    {"id": "2", "joined": "TBD", "email": ""},
    {"id": "2", "joined": "2026-01-07", "email": "NA"},
    {"id": "", "joined": "2026-02-30", "email": "d@example.com"},
]


def run(check):
    return check.run(HEADERS, ROWS, profile_rows(HEADERS, ROWS))


# --- Stage 3: the three checks -------------------------------------------------


def test_null_rate_warns_above_limit():
    findings = run(NullRateCheck(max_null_pct=40))
    assert [(f.column, f.severity) for f in findings] == [("email", Severity.WARNING)]
    assert findings[0].check == "null_rate"
    assert "50.0%" in findings[0].message


def test_null_rate_quiet_at_or_below_limit():
    assert run(NullRateCheck(max_null_pct=50)) == []


def test_bad_dates_reports_values_and_row_numbers():
    [finding] = run(BadDateCheck())
    assert finding.column == "joined"
    assert finding.severity is Severity.ERROR
    assert finding.rows == (2, 4)  # data rows, counting from 1
    assert "TBD" in finding.message and "2026-02-30" in finding.message


def test_duplicate_key_reports_each_repeated_value():
    [finding] = run(DuplicateKeyCheck(key="id"))
    assert finding.severity is Severity.ERROR
    assert finding.rows == (2, 3)
    assert "id=2" in finding.message


def test_duplicate_key_ignores_null_keys():
    rows = [{"id": ""}, {"id": "NA"}, {"id": "1"}]
    check = DuplicateKeyCheck(key="id")
    assert check.run(["id"], rows, profile_rows(["id"], rows)) == []


def test_duplicate_key_missing_column_is_an_error():
    [finding] = run(DuplicateKeyCheck(key="customer_id"))
    assert finding.severity is Severity.ERROR
    assert "not found" in finding.message


def test_checks_have_default_names():
    assert NullRateCheck().name == "null_rate"
    assert BadDateCheck().name == "bad_dates"
    assert DuplicateKeyCheck(key="id").name == "duplicate_key"


# --- Stage 3: run_checks and the Protocol --------------------------------------


def test_run_checks_sorts_most_severe_first():
    checks = [NullRateCheck(max_null_pct=10), BadDateCheck(), DuplicateKeyCheck(key="id")]
    findings = run_checks(checks, HEADERS, ROWS, profile_rows(HEADERS, ROWS))
    severities = [f.severity for f in findings]
    assert severities == sorted(severities, key=lambda s: s.rank, reverse=True)
    assert len(findings) == 4  # 2 null-rate warnings, 1 bad-date error, 1 duplicate error


def test_any_object_with_the_right_shape_is_a_check():
    class AlwaysInfo:  # does not inherit from anything
        name = "always_info"

        def run(self, headers, rows, profile):
            return [Finding(self.name, None, Severity.INFO, "hello")]

    check: Check = AlwaysInfo()
    findings = run_checks([check], HEADERS, ROWS, profile_rows(HEADERS, ROWS))
    assert [f.check for f in findings] == ["always_info"]
