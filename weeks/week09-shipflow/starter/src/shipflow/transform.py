"""Run dbt from Python (used by tests and by anything that isn't Dagster)."""

import os
from pathlib import Path

from dbt.cli.main import dbtRunner

DBT_DIR = Path(__file__).resolve().parents[2] / "transform"


def run_dbt(*args: str, db: Path | None = None) -> None:
    """Run a dbt command against the given warehouse file. Raises if dbt fails."""
    if db is not None:
        os.environ["SHIPFLOW_DB"] = str(db)
    result = dbtRunner().invoke(
        [*args, "--project-dir", str(DBT_DIR), "--profiles-dir", str(DBT_DIR), "--quiet"]
    )
    if not result.success:
        raise RuntimeError(f"dbt {' '.join(args)} failed: {result.exception}")
