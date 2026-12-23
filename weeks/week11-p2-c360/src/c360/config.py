"""Every setting comes from the environment, with defaults that work on a laptop."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    warehouse: Path
    app_db: Path
    landing: Path
    pg_dsn: str
    helpdesk_url: str
    helpdesk_key: str

    @classmethod
    def from_env(cls) -> Settings:
        env = os.environ.get
        return cls(
            warehouse=Path(env("C360_WAREHOUSE", str(REPO / "warehouse.duckdb"))),
            app_db=Path(env("C360_APP_DB", str(REPO / "app.sqlite"))),
            landing=Path(env("C360_LANDING", str(REPO / "landing"))),
            pg_dsn=env("C360_PG_DSN", "postgresql://shipfast:shipfast@localhost:5432/shipfast"),
            helpdesk_url=env("C360_HELPDESK_URL", "http://127.0.0.1:8070"),
            helpdesk_key=env("C360_HELPDESK_KEY", "dev-helpdesk-key"),
        )
