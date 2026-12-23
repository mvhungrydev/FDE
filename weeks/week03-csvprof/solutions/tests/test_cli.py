"""Tests for the csvprof command line. Run with: uv run pytest tests/test_cli.py"""

import json
from importlib.metadata import entry_points
from importlib.metadata import version as package_version

from typer.testing import CliRunner

from csvprof.cli import app

runner = CliRunner()

CLEAN = "id,joined\n1,2026-01-05\n2,2026-01-06\n"
BAD_DATES = "id,joined\n1,2026-01-05\n2,2026-02-30\n3,01/07/2026\n"


def make_csv(tmp_path, text):
    path = tmp_path / "data.csv"
    path.write_text(text, encoding="utf-8")
    return path


# --- Stage 6: the profile command --------------------------------------------


def test_profile_prints_table(tmp_path):
    result = runner.invoke(app, ["profile", str(make_csv(tmp_path, CLEAN))])
    assert result.exit_code == 0, result.output
    assert "Rows: 2" in result.output
    assert "joined" in result.output


def test_profile_json_is_valid(tmp_path):
    result = runner.invoke(app, ["profile", str(make_csv(tmp_path, BAD_DATES)), "--json"])
    assert result.exit_code == 0, result.output
    report = json.loads(result.output)
    assert report["row_count"] == 3
    joined = report["columns"][1]
    assert joined["is_date"] is True
    assert joined["bad_dates"] == ["2026-02-30"]


def test_strict_fails_on_bad_dates(tmp_path):
    result = runner.invoke(app, ["profile", str(make_csv(tmp_path, BAD_DATES)), "--strict"])
    assert result.exit_code == 1


def test_strict_passes_on_clean_file(tmp_path):
    result = runner.invoke(app, ["profile", str(make_csv(tmp_path, CLEAN)), "--strict"])
    assert result.exit_code == 0, result.output


def test_missing_file_is_a_usage_error(tmp_path):
    result = runner.invoke(app, ["profile", str(tmp_path / "nope.csv")])
    assert result.exit_code == 2


# --- Stage 1 and 7: packaging -------------------------------------------------


def test_version_command():
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    # Week 3 bumps the version to 0.3.0: compare with the installed metadata instead of
    # hard-coding it, so this test survives every future release.
    assert result.output.strip() == package_version("csvprof")


def test_console_script_is_registered():
    scripts = {ep.name: ep.value for ep in entry_points(group="console_scripts")}
    assert scripts.get("csvprof") == "csvprof.cli:app"


# --- Week 2, Stage 6: the check and validate commands --------------------------

CUSTOMERS = (
    "customer_id,full_name,email,signup_date,city,lifetime_value\n"
    "1,Ana Ruiz,ana@example.com,2025-03-14,Dallas,10\n"
    "2,Ben Carter,ben@example,2025-03-15,Austin,20\n"
    "2,Ben Carter,ben@example.com,TBD,Austin,20\n"
)
CLEAN_CUSTOMERS = (
    "customer_id,full_name,email,signup_date,city,lifetime_value\n"
    "1,Ana Ruiz,ana@example.com,2025-03-14,Dallas,10\n"
)


def make_config(tmp_path, text):
    path = tmp_path / "csvprof.toml"
    path.write_text(text)
    return path


def test_check_reports_findings_and_fails(tmp_path):
    config = make_config(tmp_path, 'key = "customer_id"\n')
    result = runner.invoke(
        app, ["check", str(make_csv(tmp_path, CUSTOMERS)), "--config", str(config)]
    )
    assert result.exit_code == 1
    assert "duplicate_key" in result.output
    assert "bad_dates" in result.output


def test_check_clean_file_passes(tmp_path):
    result = runner.invoke(app, ["check", str(make_csv(tmp_path, CLEAN_CUSTOMERS))])
    assert result.exit_code == 0, result.output
    assert "No issues found." in result.output


def test_check_warnings_only_fail_when_fail_on_is_warning(tmp_path):
    text = "id,email\n1,\n2,\n3,a@example.com\n"
    csv_path = str(make_csv(tmp_path, text))
    assert runner.invoke(app, ["check", csv_path]).exit_code == 0
    strict = make_config(tmp_path, 'fail_on = "warning"\n')
    assert runner.invoke(app, ["check", csv_path, "--config", str(strict)]).exit_code == 1


def test_check_json_output(tmp_path):
    config = make_config(tmp_path, 'key = "customer_id"\n')
    result = runner.invoke(
        app, ["check", str(make_csv(tmp_path, CUSTOMERS)), "--config", str(config), "--json"]
    )
    findings = json.loads(result.output)
    assert {f["check"] for f in findings} == {"duplicate_key", "bad_dates"}


def test_check_bad_config_is_a_usage_error(tmp_path):
    config = make_config(tmp_path, "max_nul_pct = 5\n")
    result = runner.invoke(
        app, ["check", str(make_csv(tmp_path, CLEAN_CUSTOMERS)), "--config", str(config)]
    )
    assert result.exit_code == 2


def test_validate_reports_rejected_rows(tmp_path):
    result = runner.invoke(app, ["validate", str(make_csv(tmp_path, CUSTOMERS))])
    assert result.exit_code == 1
    assert "1 valid, 2 rejected" in result.output


def test_validate_writes_valid_rows_as_json_lines(tmp_path):
    out = tmp_path / "valid.jsonl"
    result = runner.invoke(
        app, ["validate", str(make_csv(tmp_path, CLEAN_CUSTOMERS)), "--out", str(out)]
    )
    assert result.exit_code == 0, result.output
    [line] = out.read_text().splitlines()
    assert json.loads(line)["customer_id"] == 1
