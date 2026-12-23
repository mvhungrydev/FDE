from pathlib import Path

import boto3
from botocore.stub import Stubber

from custcloud.policies import lint_permissions, lint_trust, load
from custcloud.preflight import (
    check_bedrock,
    check_identity,
    check_no_egress,
    check_private_dns,
    report,
)

POLICIES = Path(__file__).resolve().parents[1] / "policies"
ROLE = "arn:aws:iam::222222222222:role/ShipFastP3App"


def test_private_dns():
    ok = check_private_dns(
        "bedrock-mantle.us-east-1.api.aws", lambda h: ["10.42.0.17", "10.42.1.9"]
    )
    assert ok.ok and "10.42.0.17" in ok.detail
    public = check_private_dns("x", lambda h: ["10.42.0.17", "52.94.0.10"])
    assert not public.ok and "52.94.0.10" in public.detail and "private DNS" in public.detail
    assert not check_private_dns("x", lambda h: []).ok

    def broken(host):
        raise OSError("Name or service not known")

    assert "does not resolve" in check_private_dns("x", broken).detail


def test_no_egress():
    targets = [("pypi.org", 443), ("api.anthropic.com", 443)]
    assert check_no_egress(targets, lambda h, p, t: False).ok
    leak = check_no_egress(targets, lambda h, p, t: h == "pypi.org")
    assert not leak.ok and leak.detail == "reached pypi.org:443"


def test_identity():
    sts = boto3.client(
        "sts", region_name="us-east-1", aws_access_key_id="a", aws_secret_access_key="b"
    )
    with Stubber(sts) as stub:
        stub.add_response(
            "get_caller_identity",
            {
                "Arn": "arn:aws:sts::222222222222:assumed-role/ShipFastP3App/p3-preflight",
                "Account": "222222222222",
                "UserId": "AROA:p3",
            },
        )
        stub.add_response(
            "get_caller_identity",
            {
                "Arn": "arn:aws:sts::111111111111:assumed-role/Admin/me",
                "Account": "111111111111",
                "UserId": "AROA:me",
            },
        )
        assert check_identity(sts, ROLE).ok
        assert not check_identity(sts, ROLE).ok  # wrong account, wrong role


def test_bedrock_check_reports_failures():
    class Broken:
        class messages:  # noqa: N801
            @staticmethod
            def create(**kw):
                raise PermissionError("not authorized to perform bedrock-mantle:CreateInference")

    check = check_bedrock(Broken(), "anthropic.claude-haiku-5-5")
    assert not check.ok and "CreateInference" in check.detail


def test_report(capsys):
    from custcloud.preflight import Check

    assert report([Check("a", True, "fine"), Check("b", False, "bad")]) == 1
    assert "1/2 passed" in capsys.readouterr().out


VALUES = {
    "vendor_account_id": "111111111111",
    "external_id": "ext-123",
    "account_id": "222222222222",
    "data_bucket": "p3-data",
    "mantle_model_arns": '["arn:aws:bedrock-mantle:us-east-1:222222222222:model/x"]',
}


def test_shipped_policies_are_clean():
    assert lint_trust(load(POLICIES / "trust-vendor.json", **VALUES), "222222222222") == []
    for name in ("app-bedrock.json", "endpoint-bedrock.json"):
        assert lint_permissions(load(POLICIES / name, **VALUES)) == [], name


def test_trust_problems():
    no_external = {
        "Statement": [
            {
                "Effect": "Allow",
                "Action": "sts:AssumeRole",
                "Principal": {"AWS": "arn:aws:iam::111111111111:root"},
            }
        ]
    }
    assert "without sts:ExternalId" in lint_trust(no_external, "222222222222")[0]
    anyone = {
        "Statement": [{"Effect": "Allow", "Principal": {"AWS": "*"}, "Action": "sts:AssumeRole"}]
    }
    assert lint_trust(anyone, "222222222222") == ["statement 0: trusts any AWS principal"]
    own = {
        "Statement": [
            {
                "Effect": "Allow",
                "Action": "sts:AssumeRole",
                "Principal": {"AWS": "arn:aws:iam::222222222222:role/ci"},
            }
        ]
    }
    assert lint_trust(own, "222222222222") == []
    service = {
        "Statement": [
            {
                "Effect": "Allow",
                "Action": "sts:AssumeRole",
                "Principal": {"Service": "ecs-tasks.amazonaws.com"},
            }
        ]
    }
    assert lint_trust(service, "222222222222") == []


def test_permission_problems():
    bad = {
        "Statement": [
            {"Effect": "Allow", "Action": "*", "Resource": "*"},
            {"Effect": "Allow", "Action": ["bedrock:*"], "Resource": "*"},
            {"Effect": "Allow", "Action": ["bedrock-mantle:CreateInference"], "Resource": "*"},
            {"Effect": "Allow", "Principal": "*", "Action": ["s3:GetObject"], "Resource": "x"},
            {"Effect": "Deny", "Action": "*", "Resource": "*"},
        ]
    }
    problems = lint_permissions(bad)
    assert problems == [
        "statement 0: Action is *",
        "statement 1: service-wide wildcard bedrock:*",
        "statement 2: bedrock-mantle:CreateInference on Resource * (name the models)",
        "statement 3: any principal, with no condition",
    ]
