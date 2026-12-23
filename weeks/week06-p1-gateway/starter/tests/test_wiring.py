"""Tests for settings, real wiring and JSON logs."""

import json
import logging

from fastapi.testclient import TestClient

from gateway.app import create_app
from gateway.logs import JsonFormatter, request_id
from gateway.upstreams import CrmUpstream, WeatherUpstream


def test_create_app_reads_settings_from_environment(monkeypatch):
    monkeypatch.setenv("GATEWAY_API_KEYS", '["from-env"]')
    monkeypatch.setenv("GATEWAY_CRM_BASE_URL", "http://crm.internal:9000")
    app = create_app()
    assert isinstance(app.state.deps.crm, CrmUpstream)
    assert isinstance(app.state.deps.weather, WeatherUpstream)
    assert app.state.deps.api_keys == ["from-env"]
    assert TestClient(app).get("/v1/customers").status_code == 401


def test_json_log_lines_carry_the_request_id():
    record = logging.LogRecord("gateway", logging.INFO, __file__, 1, "handled %s", ("x",), None)
    record.status = 200
    token = request_id.set("abc")
    try:
        line = json.loads(JsonFormatter().format(record))
    finally:
        request_id.reset(token)
    assert line["message"] == "handled x"
    assert line["request_id"] == "abc"
    assert line["status"] == 200


def test_json_log_includes_errors():
    try:
        raise ValueError("bad")
    except ValueError:
        import sys

        record = logging.LogRecord("g", logging.ERROR, __file__, 1, "failed", (), sys.exc_info())
    line = json.loads(JsonFormatter().format(record))
    assert "ValueError: bad" in line["error"]
