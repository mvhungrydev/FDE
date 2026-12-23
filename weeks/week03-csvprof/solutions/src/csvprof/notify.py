"""Send a short summary of findings to a chat webhook (Slack, Teams and similar)."""

from collections.abc import Sequence

import httpx

from csvprof.models import Finding, Severity


def summarise(findings: Sequence[Finding]) -> str:
    """One line a human can read in a chat channel."""
    errors = sum(1 for f in findings if f.severity is Severity.ERROR)
    warnings = sum(1 for f in findings if f.severity is Severity.WARNING)
    if not findings:
        return "csvprof: no issues found"
    return f"csvprof: {errors} error(s), {warnings} warning(s)"


def send_summary(webhook_url: str, findings: Sequence[Finding], client: httpx.Client) -> None:
    """POST the summary as JSON. Raises httpx.HTTPStatusError if the webhook refuses it.

    The client is passed in rather than created here, so tests can hand in a
    client whose transport never touches the network.
    """
    response = client.post(webhook_url, json={"text": summarise(findings)}, timeout=10)
    response.raise_for_status()
