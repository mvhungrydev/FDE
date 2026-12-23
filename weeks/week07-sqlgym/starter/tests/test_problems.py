"""Grades problems/01 to 20 against the answer key. Run one: uv run pytest -k 07"""

import json

import pytest

from sqlgym.grading import ANSWERS, PROBLEMS, query_text, run

PROBLEM_FILES = sorted(p for p in PROBLEMS.glob("*.sql") if not p.name.startswith("21"))


@pytest.mark.parametrize("path", PROBLEM_FILES, ids=[p.stem[:2] for p in PROBLEM_FILES])
def test_problem(conn, path):
    sql = query_text(path)
    if not sql:
        pytest.fail(f"{path.name}: no query written yet")
    expected = json.loads((ANSWERS / f"{path.stem}.json").read_text())
    got = run(conn, sql)
    assert got["columns"] == expected["columns"], "column names or order differ"
    assert len(got["rows"]) == len(expected["rows"]), "wrong number of rows"
    for n, (mine, theirs) in enumerate(zip(got["rows"], expected["rows"], strict=True), start=1):
        assert mine == theirs, f"row {n} differs"
