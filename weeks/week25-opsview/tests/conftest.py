import httpx2
import pytest
from anthropic import Anthropic

from opsview.telemetry import setup

# OpenTelemetry allows one global tracer provider per process. The Anthropic SDK creates
# its spans through the global provider, so the tests install one in-memory set, once.
TELEMETRY = setup("p3-triage", "1.4.0", "test", make_global=True)


@pytest.fixture
def telemetry():
    TELEMETRY.spans.clear()
    return TELEMETRY


def reply(model="claude-haiku-5-5", text="late", input_tokens=1200, output_tokens=40, cache_read=0):
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": [{"type": "text", "text": text}],
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cache_read_input_tokens": cache_read,
        },
    }


def fake_claude(*replies, status=200):
    queue = list(replies)

    def handler(request):
        if status != 200:
            return httpx2.Response(
                status, json={"type": "error", "error": {"type": "api_error", "message": "boom"}}
            )
        return httpx2.Response(200, json=queue.pop(0))

    return Anthropic(
        api_key="test",
        max_retries=0,
        http_client=httpx2.Client(transport=httpx2.MockTransport(handler)),
    )
