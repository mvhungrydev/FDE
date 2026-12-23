import json
from datetime import UTC, datetime

import boto3
import httpx2
import pytest
from botocore.stub import Stubber

from custcloud.bedrock import ClaudeFactory, bedrock_model, vpce_base_url
from custcloud.credentials import AssumedRole

ROLE = "arn:aws:iam::222222222222:role/ShipFastP3App"


def sts_with(*keys, expires=(1_000_000_000 + 3600,)):
    sts = boto3.client(
        "sts", region_name="us-east-1", aws_access_key_id="me", aws_secret_access_key="me"
    )
    stub = Stubber(sts)
    for i, key in enumerate(keys):
        stub.add_response(
            "assume_role",
            {
                "Credentials": {
                    "AccessKeyId": key,
                    "SecretAccessKey": f"secret-{key}",
                    "SessionToken": f"token-{key}",
                    "Expiration": datetime.fromtimestamp(expires[min(i, len(expires) - 1)], UTC),
                },
                "AssumedRoleUser": {
                    "AssumedRoleId": "AROAEXAMPLE:p3",
                    "Arn": "arn:aws:sts::222222222222:assumed-role/ShipFastP3App/p3",
                },
            },
            {
                "RoleArn": ROLE,
                "RoleSessionName": "p3-worker",
                "ExternalId": "ext-123",
                "DurationSeconds": 3600,
                "SourceIdentity": "mike@shipfast.example",
            },
        )
    stub.activate()
    return sts, stub


def role(sts, now):
    return AssumedRole(
        sts, ROLE, "ext-123", "p3-worker", "mike@shipfast.example", clock=lambda: now[0]
    )


def test_assume_once_then_refresh_before_expiry():
    now = [1_000_000_000.0]
    sts, stub = sts_with(
        "ASIAEXAMPLE0000001", "ASIAEXAMPLE0000002", expires=(1_000_003_600, 1_000_007_200)
    )
    r = role(sts, now)
    assert r.get().access_key == "ASIAEXAMPLE0000001"
    now[0] += 3000  # 600 s left: still fine
    assert r.get().access_key == "ASIAEXAMPLE0000001" and r.refreshes == 1
    now[0] += 301  # 299 s left: inside the margin
    assert r.get().access_key == "ASIAEXAMPLE0000002" and r.refreshes == 2
    stub.assert_no_pending_responses()  # parameters matched exactly


def test_session_names_are_checked():
    with pytest.raises(ValueError):
        AssumedRole(None, ROLE, "x", "has spaces in it")


@pytest.mark.parametrize(
    "model, endpoint, geo, expected",
    [
        ("claude-sonnet-5-5", "mantle", "us", "anthropic.claude-sonnet-5-5"),
        ("claude-haiku-5-5", "runtime", "us", "us.anthropic.claude-haiku-5-5"),
        ("claude-opus-5-5", "runtime", "global", "global.anthropic.claude-opus-5-5"),
    ],
)
def test_bedrock_model_ids(model, endpoint, geo, expected):
    assert bedrock_model(model, endpoint, geo) == expected


def test_bedrock_model_ids_refuse_unknowns():
    with pytest.raises(ValueError):
        bedrock_model("claude-sonnet-4", "mantle")
    with pytest.raises(ValueError):
        bedrock_model("claude-haiku-5-5", "runtime", "mars")


def test_vpce_base_url_keeps_the_anthropic_path():
    dns = "vpce-0abc-xyz.bedrock-mantle.us-east-1.vpce.amazonaws.com"
    assert vpce_base_url(dns, "mantle") == f"https://{dns}/anthropic"
    assert vpce_base_url(f"https://{dns}/", "runtime") == f"https://{dns}"


REPLY = {
    "id": "msg_1",
    "type": "message",
    "role": "assistant",
    "model": "m",
    "content": [{"type": "text", "text": "pong"}],
    "stop_reason": "end_turn",
    "stop_sequence": None,
    "usage": {"input_tokens": 3, "output_tokens": 1},
}


class FakeRole:
    def __init__(self):
        from custcloud.credentials import Creds

        self.creds = Creds("ASIA1", "s1", "t1", 2e9)

    def get(self):
        return self.creds


def factory(endpoint="mantle", base_url=None):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx2.Response(200, json=REPLY)

    fake = FakeRole()
    f = ClaudeFactory(
        fake,
        "us-east-1",
        endpoint,
        base_url,
        {"http_client": httpx2.Client(transport=httpx2.MockTransport(handler))},
    )
    return f, fake, seen


def ask(client, model):
    return client.messages.create(
        model=model, max_tokens=1, messages=[{"role": "user", "content": "ping"}]
    )


def test_mantle_requests_are_signed_with_the_role(monkeypatch):
    f, _, seen = factory()
    ask(f.client(), "anthropic.claude-haiku-5-5")
    request = seen[0]
    assert str(request.url) == "https://bedrock-mantle.us-east-1.api.aws/anthropic/v1/messages"
    assert request.headers["authorization"].startswith("AWS4-HMAC-SHA256 Credential=ASIA1/")
    assert "/us-east-1/bedrock-mantle/aws4_request" in request.headers["authorization"]
    assert request.headers["x-amz-security-token"] == "t1"
    assert json.loads(request.content)["model"] == "anthropic.claude-haiku-5-5"


def test_runtime_puts_the_profile_in_the_path():
    f, _, seen = factory("runtime")
    ask(f.client(), "us.anthropic.claude-haiku-5-5")
    assert seen[0].url.path == "/model/us.anthropic.claude-haiku-5-5/invoke"
    assert "/us-east-1/bedrock/aws4_request" in seen[0].headers["authorization"]


def test_vpc_endpoint_dns_name_with_the_right_path():
    dns = "vpce-0abc-xyz.bedrock-mantle.us-east-1.vpce.amazonaws.com"
    f, _, seen = factory(base_url=vpce_base_url(dns, "mantle"))
    ask(f.client(), "anthropic.claude-haiku-5-5")
    assert str(seen[0].url) == f"https://{dns}/anthropic/v1/messages"


def test_client_is_rebuilt_only_when_credentials_change():
    from custcloud.credentials import Creds

    f, fake, seen = factory()
    first = f.client()
    assert f.client() is first
    fake.creds = Creds("ASIA2", "s2", "t2", 2e9 + 3600)  # the role refreshed
    second = f.client()
    assert second is not first
    ask(second, "anthropic.claude-haiku-5-5")
    assert "Credential=ASIA2/" in seen[-1].headers["authorization"]
