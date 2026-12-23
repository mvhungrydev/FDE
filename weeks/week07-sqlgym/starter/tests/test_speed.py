"""Grades problems/21_speed_up.sql: same answer, at least 10x faster, no sequential scan."""

from sqlgym.grading import PROBLEMS, SLOW_QUERY, explain, query_text, run


def drop_extra_indexes(conn):
    names = conn.execute(
        "SELECT indexname FROM pg_indexes WHERE tablename = 'events' AND indexname <> 'events_pkey'"
    ).fetchall()
    for (name,) in names:
        conn.execute(f'DROP INDEX "{name}"')


def best_of_three(conn, sql):
    runs = [explain(conn, sql) for _ in range(3)]
    return runs[-1][0], min(ms for _, ms in runs)


def test_speed_up(conn):
    drop_extra_indexes(conn)
    expected = run(conn, SLOW_QUERY)
    plan_before, before_ms = best_of_three(conn, SLOW_QUERY)
    assert "Seq Scan on events" in plan_before  # sanity check: it starts slow

    ddl = query_text(PROBLEMS / "21_speed_up.sql")
    assert ddl, "write your CREATE INDEX statement(s) in problems/21_speed_up.sql"
    for statement in filter(None, (s.strip() for s in ddl.split(";"))):
        conn.execute(statement)
    conn.execute("ANALYZE events")

    plan_after, after_ms = best_of_three(conn, SLOW_QUERY)
    print(f"\nbefore {before_ms:.2f} ms, after {after_ms:.2f} ms\n{plan_after}")
    assert run(conn, SLOW_QUERY) == expected, "the answer changed"
    assert "Seq Scan on events" not in plan_after
    assert after_ms * 10 <= before_ms, f"only {before_ms / after_ms:.1f}x faster"
