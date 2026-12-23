"""Tests for csvprof.notify, written in Week 3. No test here touches the network."""

import json

import httpx
import pytest

from csvprof.models import Finding, Severity
from csvprof.notify import send_summary, summarise

URL = "https://hooks.example.com/abc"


def recording_client(status: int = 200) -> tuple[httpx.Client, list[httpx.Request]]:
    """A real httpx.Client whose transport records requests instead of sending them."""
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(status)

    return httpx.Client(transport=httpx.MockTransport(handler)), sent


def test_summary_counts_by_severity(mixed_findings):
    assert summarise(mixed_findings) == "csvprof: 2 error(s), 1 warning(s)"


def test_summary_of_nothing():
    assert summarise([]) == "csvprof: no issues found"


def test_summary_warnings_only():
    findings = [Finding("null_rate", "x", Severity.WARNING, "m")]
    assert summarise(findings) == "csvprof: 0 error(s), 1 warning(s)"


def test_send_posts_json_to_the_webhook(mixed_findings):
    client, sent = recording_client()
    send_summary(URL, mixed_findings, client)
    [request] = sent
    assert request.method == "POST"
    assert str(request.url) == URL
    assert json.loads(request.content) == {"text": "csvprof: 2 error(s), 1 warning(s)"}


@pytest.mark.parametrize("status", [400, 404, 500, 503])
def test_send_raises_when_the_webhook_refuses(mixed_findings, status):
    client, _ = recording_client(status)
    with pytest.raises(httpx.HTTPStatusError):
        send_summary(URL, mixed_findings, client)
