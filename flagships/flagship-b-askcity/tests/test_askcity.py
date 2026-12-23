from datetime import date
from pathlib import Path

import duckdb
import pytest

from askcity import evals
from askcity.answer import answer, coverage
from askcity.cli import run_golden
from askcity.db import connect
from askcity.guard import UnsafeSQL, check
from askcity.plan import Refusal, plan, tool_schema
from askcity.semantic import Layer, MetricQuery, SemanticError

ROOT = Path(__file__).resolve().parents[1]
LAYER = Layer.load(ROOT / "semantic.yaml")
CON = connect(ROOT / "data")
TABLES = {"requests", "permits"}


def test_compile_binds_values_and_never_inlines_them():
    sql, params = LAYER.compile(
        MetricQuery(
            "median_days_to_close",
            ("community_area",),
            {"sr_type": "Pothole'; DROP TABLE x;--"},
            date(2026, 1, 1),
            date(2027, 1, 1),
        )
    )
    assert sql == (
        "SELECT community_area AS community_area, median(date_diff('day', "
        "created_date, closed_date)) AS median_days_to_close FROM requests "
        "WHERE status = 'Completed' AND sr_type = ? AND created_date >= ? "
        "AND created_date < ? GROUP BY community_area ORDER BY community_area "
        "LIMIT 100"
    )
    assert params == ["Pothole'; DROP TABLE x;--", date(2026, 1, 1), date(2027, 1, 1)]
    assert CON.execute(sql, params).fetchall() == []


def test_compile_without_dimensions_or_filters():
    assert LAYER.compile(MetricQuery("permits")) == (
        "SELECT count(*) AS permits FROM permits LIMIT 100",
        [],
    )


def test_compile_refuses_what_the_layer_does_not_define():
    with pytest.raises(SemanticError, match="unknown metric 'crime'"):
        LAYER.compile(MetricQuery("crime"))
    with pytest.raises(SemanticError, match="cannot be broken down by 'sr_type'"):
        LAYER.compile(MetricQuery("permits", ("sr_type",)))
    with pytest.raises(SemanticError, match="by 'street'"):
        LAYER.compile(MetricQuery("requests", filters={"street": "Main"}))


def test_guard_allows_reading():
    assert check("SELECT sr_type, count(*) FROM requests GROUP BY 1", TABLES) == (
        "SELECT sr_type, COUNT(*) FROM requests GROUP BY 1 LIMIT 1000"
    )
    with_cte = "WITH p AS (SELECT * FROM requests) SELECT count(*) FROM p LIMIT 5"
    assert check(with_cte, TABLES).endswith("LIMIT 5")
    assert check("SELECT * FROM permits LIMIT 50000", TABLES).endswith("LIMIT 1000")


@pytest.mark.parametrize(
    "sql, message",
    [
        ("DROP TABLE requests", "only SELECT"),
        ("SELECT 1; DELETE FROM requests", "one statement"),
        ("SELECT * FROM read_csv('/etc/passwd')", "table functions are not allowed"),
        ("SELECT * FROM duckdb_secrets()", "table functions are not allowed"),
        ("SELECT * FROM 'data/requests.csv'", "table 'data/requests.csv' is not allowed"),
        ("SELECT (SELECT 1 FROM users)", "table 'users' is not allowed"),
        ("UPDATE requests SET status = 'Completed'", "only SELECT"),
        ("COPY requests TO 'out.csv'", "only SELECT"),
    ],
)
def test_guard_refuses(sql, message):
    with pytest.raises(UnsafeSQL, match=message):
        check(sql, TABLES)


def test_the_engine_stops_what_a_guard_bug_lets_through():
    # Run straight against the engine, as if the guard had a bug: file access is off.
    with pytest.raises(duckdb.PermissionException):
        CON.execute("SELECT * FROM read_csv('/etc/hostname')")
    with pytest.raises(duckdb.Error):
        CON.execute("SET enable_external_access = true")


COVER = coverage(CON, LAYER)


def test_coverage():
    assert COVER["requests"][0] == date(2025, 1, 1)
    assert COVER["requests"][1] <= date(2026, 12, 31)


def test_plan_refuses_honestly():
    assert plan({"metric": "none", "reason": "no such data"}, LAYER, COVER) == Refusal(
        "no such data"
    )
    assert plan({"metric": "crime"}, LAYER, COVER) == Refusal("there is no metric called 'crime'")
    assert plan(
        {"metric": "requests", "start": "2023-01-01", "end": "2024-01-01"}, LAYER, COVER
    ).reason.startswith("the data covers 2025-01-01 to ")
    assert plan(
        {"metric": "requests", "start": "2026-03-01", "end": "2026-02-01"}, LAYER, COVER
    ) == Refusal("the period 2026-03-01 to 2026-02-01 is empty")
    assert plan({"metric": "requests", "start": "March"}, LAYER, COVER) == Refusal(
        "the dates were not in YYYY-MM-DD form"
    )
    q = plan({"metric": "requests", "dimensions": ["year"], "start": "2026-01-01"}, LAYER, COVER)
    assert q == MetricQuery("requests", ("year",), {}, date(2026, 1, 1), None)


def test_tool_schema_comes_from_the_layer():
    schema = tool_schema(LAYER)
    assert schema["input_schema"]["properties"]["metric"]["enum"][-1] == "none"
    assert "median days from a request" in schema["description"]


def test_answers_show_their_working():
    got = answer(
        "Open in Pilsen?",
        {"metric": "open_requests", "filters": {"community_area": "Pilsen"}},
        CON,
        LAYER,
    )
    assert got.sql.startswith("SELECT count(*) AS open_requests FROM requests WHERE")
    assert got.params == ["Pilsen"] and got.columns == ["open_requests"]
    assert (
        got.rows
        == CON.execute(
            "SELECT count(*) FROM requests WHERE status = 'Open' AND community_area = 'Pilsen'"
        ).fetchall()
    )
    assert answer(
        "streets?", {"metric": "requests", "dimensions": ["street"]}, CON, LAYER
    ).refusal.startswith("requests cannot be broken down by 'street'")


def test_same_rows():
    assert evals.same_rows([("a", 1.004), ("b", 2.0)], [("b", 2.0), ("a", 1.0)])
    assert not evals.same_rows([("a", 1.0)], [("a", 1.0), ("a", 1.0)])
    assert not evals.same_rows([("a", 1.01)], [("a", 1.0)])


def test_score_counts_every_kind_of_mistake():
    s = evals.score(
        [
            (False, [(1,)], [(1,)]),
            (False, [(2,)], [(3,)]),
            (False, None, [(1,)]),
            (True, None, None),
            (True, [(5,)], None),
        ]
    )
    assert (
        s.answered,
        s.correct,
        s.should_refuse,
        s.refused_correctly,
        s.refused_wrongly,
        s.answered_wrongly,
    ) == (3, 1, 2, 1, 1, 1)
    assert round(s.accuracy, 3) == 0.333


def test_golden_set_passes():
    s = run_golden(ROOT)
    assert (s.correct, s.answered, s.refused_correctly, s.should_refuse) == (6, 6, 3, 3)
