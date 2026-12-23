import json

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from shipfast_mcp.access import Caller
from shipfast_mcp.audit import AuditLog
from shipfast_mcp.ratelimit import RateLimiter


def test_bucket_allows_a_burst_then_refills():
    t = [0.0]
    limiter = RateLimiter(rate=2.0, burst=3, clock=lambda: t[0])
    for _ in range(3):
        limiter.take("dana")
    with pytest.raises(ToolError, match=r"retry in 0\.5s"):
        limiter.take("dana")
    limiter.take("ray")  # everyone has their own bucket
    t[0] += 0.5
    limiter.take("dana")  # one token back after half a second
    t[0] += 100
    for _ in range(3):
        limiter.take("dana")  # refilled, but never past the burst
    with pytest.raises(ToolError):
        limiter.take("dana")


def test_audit_writes_one_line_per_call_whatever_happens(tmp_path):
    log = AuditLog(tmp_path / "audit.jsonl")
    caller = Caller.local()
    with log.call(caller, "get_shipment", {"shipment_id": "SH-0007147"}):
        pass
    with pytest.raises(ToolError), log.call(caller, "get_shipment", {"shipment_id": "x"}):
        raise ToolError("not a shipment id")
    with log.call(caller, "hold_shipment", {"reason": "r" * 500}) as rec:
        rec.outcome = "declined"
    lines = [json.loads(line) for line in (tmp_path / "audit.jsonl").read_text().splitlines()]
    assert [e["outcome"] for e in lines] == ["ok", "error", "declined"]
    assert lines[1]["detail"] == "not a shipment id"
    assert len(lines[2]["args"]["reason"]) == 200
    assert {"ts", "subject", "client_id", "tool", "args", "ms"} <= set(lines[0])
    assert lines[0]["subject"] == "local-operator"
