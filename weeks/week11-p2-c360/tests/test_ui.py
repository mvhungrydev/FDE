from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

UI = str(Path(__file__).resolve().parents[1] / "src" / "c360" / "ui.py")


@pytest.fixture
def app(warehouse, tmp_path, monkeypatch):
    monkeypatch.setenv("C360_WAREHOUSE", str(warehouse))
    monkeypatch.setenv("C360_APP_DB", str(tmp_path / "app.sqlite"))
    at = AppTest.from_file(UI, default_timeout=30)
    at.run()
    return at


def open_customer_key(warehouse):
    import duckdb

    with duckdb.connect(str(warehouse), read_only=True) as con:
        return con.execute(
            "SELECT customer_key FROM marts.fct_shipments WHERE is_open "
            "ORDER BY shipment_id LIMIT 1"
        ).fetchone()[0]


def search(at, text):
    at.text_input(key="search").input(text).run()
    return at


def test_starts_with_a_prompt(app):
    assert not app.exception
    assert "Search for a customer" in app.info[0].value


def test_viewer_sees_data_but_cannot_escalate(app, warehouse):
    app.sidebar.selectbox(key="user").set_value("sam@shipfast.example").run()
    search(app, open_customer_key(warehouse))
    assert not app.exception
    assert len(app.metric) == 4
    assert any("Read-only" in i.value for i in app.info)
    assert not [b for b in app.button if b.key == "esc_submit"]


def test_ops_lead_escalates(app, warehouse):
    search(app, open_customer_key(warehouse))
    app.text_area(key="esc_reason").input("Customer's production line stops Friday").run()
    app.button(key="esc_submit").click().run()
    assert not app.exception
    assert "opened" in app.success[0].value


def test_refusals_are_shown_not_crashed(app, warehouse):
    search(app, open_customer_key(warehouse))
    app.text_area(key="esc_reason").input("asap").run()
    app.button(key="esc_submit").click().run()
    assert "15 characters" in app.error[0].value


def test_unknown_customer(app):
    search(app, "zzzz-no-such-company")
    assert "No customer matches" in app.warning[0].value


def test_missing_warehouse_is_explained(tmp_path, monkeypatch):
    monkeypatch.setenv("C360_WAREHOUSE", str(tmp_path / "nope.duckdb"))
    at = AppTest.from_file(UI).run()
    assert "Run the pipeline first" in at.error[0].value
