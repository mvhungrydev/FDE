"""Tests for the csvprof command line. Run with: uv run pytest tests/test_cli.py"""

import json
from importlib.metadata import entry_points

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
    assert result.output.strip() == "0.1.0"


def test_console_script_is_registered():
    scripts = {ep.name: ep.value for ep in entry_points(group="console_scripts")}
    assert scripts.get("csvprof") == "csvprof.cli:app"
