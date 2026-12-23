"""Run dbt against whichever warehouse file we are pointed at.

dbt runs in its own process. In-process, dbt-duckdb keeps its connection to the
warehouse open after it finishes, and DuckDB then refuses anyone else in the same
process who opens the file differently (read-only, as the app does).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from c360.config import REPO

PROJECT = REPO / "transform"


class DbtFailed(RuntimeError):
    pass


def run_dbt(*args: str, warehouse: Path) -> str:
    env = {**os.environ, "C360_WAREHOUSE": str(warehouse), "DO_NOT_TRACK": "1"}
    dbt = shutil.which("dbt", path=str(Path(sys.executable).parent)) or "dbt"
    command = [dbt, *args, "--project-dir", str(PROJECT), "--profiles-dir", str(PROJECT)]
    result = subprocess.run(command, env=env, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        tail = "\n".join(result.stdout.splitlines()[-25:])
        raise DbtFailed(f"dbt {' '.join(args)} failed:\n{tail}\n{result.stderr[-2000:]}")
    return result.stdout
