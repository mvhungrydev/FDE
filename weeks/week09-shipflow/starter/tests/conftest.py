import os
import shutil
from pathlib import Path

import pytest

from shipflow.transform import run_dbt

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def warehouse(tmp_path, monkeypatch) -> Path:
    """A fresh, empty warehouse file for each test."""
    path = tmp_path / "warehouse.duckdb"
    monkeypatch.setenv("SHIPFLOW_DB", str(path))
    return path


@pytest.fixture
def landing(tmp_path) -> Path:
    """A private copy of the landing folder that a test may modify."""
    copy = tmp_path / "landing"
    shutil.copytree(ROOT / "landing", copy)
    return copy




os.environ.setdefault("DO_NOT_TRACK", "1")

# Dagster reads dbt's manifest.json when definitions.py is imported, so rebuild it before
# any test module imports it. `dbt parse` writes it without touching data. Always parse:
# a manifest left over from an earlier run still describes your old models.
run_dbt("parse")
