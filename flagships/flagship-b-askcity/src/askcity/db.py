"""DuckDB loaded from the portal's CSV exports (nightly refresh in production)."""

from __future__ import annotations

from pathlib import Path

import duckdb


def connect(data: Path) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute(
        f"CREATE TABLE requests AS SELECT * FROM read_csv('{data / 'requests.csv'}', "
        "types={'created_date': 'DATE', 'closed_date': 'DATE'})"
    )
    con.execute(
        f"CREATE TABLE permits AS SELECT * FROM read_csv('{data / 'permits.csv'}', "
        "types={'issue_date': 'DATE', 'reported_cost': 'DOUBLE'})"
    )
    # Defence in depth: after loading, no query may touch files or the network, and no
    # query may turn that back on. The SQL guard alone cannot be trusted to catch everything.
    con.execute("SET enable_external_access = false")
    con.execute("SET lock_configuration = true")
    return con
