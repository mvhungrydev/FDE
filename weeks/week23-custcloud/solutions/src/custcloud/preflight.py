"""Preflight: run inside the customer's VPC before go-live, and after every change.

Each check proves one thing the security review was promised:
- identity:   we are the role the customer created, nothing else
- private dns: Bedrock's name resolves to private addresses (traffic stays on PrivateLink)
- no egress:  the internet is unreachable from here (the promise in the architecture doc)
- bedrock:    a one-token call to Claude works through the endpoint
A failed check prints what was expected and what was found, for the customer's team.

    preflight --role-arn arn:aws:iam::222222222222:role/ShipFastP3 --region us-east-1
"""

from __future__ import annotations

import argparse
import ipaddress  # noqa: F401 - used in TODO 4
import socket
import sys
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

Resolver = Callable[[str], list[str]]  # hostname -> addresses
Connector = Callable[[str, int, float], bool]  # host, port, timeout -> connected?


@dataclass
class Check:
    name: str
    ok: bool
    detail: str


def resolve(host: str) -> list[str]:
    return sorted({info[4][0] for info in socket.getaddrinfo(host, 443)})


def connects(host: str, port: int, timeout: float) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def check_identity(sts: Any, role_arn: str) -> Check:
    """get_caller_identity returns the assumed-role ARN:
    arn:aws:sts::<account>:assumed-role/<role name>/<session>."""
    arn = sts.get_caller_identity()["Arn"]
    account, name = role_arn.split(":")[4], role_arn.rsplit("/", 1)[1]
    expected = f"arn:aws:sts::{account}:assumed-role/{name}/"
    return Check("identity", arn.startswith(expected), f"caller is {arn}; expected {expected}*")


def check_private_dns(host: str, resolver: Resolver = resolve) -> Check:
    try:
        addresses = resolver(host)
    except OSError as exc:
        return Check(f"private dns {host}", False, f"does not resolve: {exc}")
    public = [a for a in addresses if not ipaddress.ip_address(a).is_private]
    if not addresses:
        return Check(f"private dns {host}", False, "no addresses")
    if public:
        return Check(
            f"private dns {host}",
            False,
            f"public addresses {public}: traffic would leave the VPC (is private "
            "DNS enabled on the interface endpoint?)",
        )
    return Check(f"private dns {host}", True, f"private addresses {addresses}")


def check_no_egress(
    targets: list[tuple[str, int]], connector: Connector = connects, timeout: float = 3.0
) -> Check:
    reached = [f"{h}:{p}" for h, p in targets if connector(h, p, timeout)]
    if reached:
        return Check("no internet egress", False, f"reached {', '.join(reached)}")
    return Check("no internet egress", True, f"{len(targets)} internet hosts unreachable")


def check_bedrock(claude: Any, model: str) -> Check:
    try:
        reply = claude.messages.create(
            model=model, max_tokens=1, messages=[{"role": "user", "content": "ping"}]
        )
    except Exception as exc:  # noqa: BLE001 - report any failure as a failed check
        return Check("bedrock call", False, f"{type(exc).__name__}: {str(exc)[:200]}")
    return Check("bedrock call", True, f"{reply.model} answered ({reply.usage.input_tokens} in)")


def report(checks: list[Check]) -> int:
    for c in checks:
        print(f"{'PASS' if c.ok else 'FAIL'}  {c.name:28} {c.detail}")
    failed = sum(not c.ok for c in checks)
    print(f"\n{len(checks) - failed}/{len(checks)} passed")
    return 1 if failed else 0


def main() -> None:  # pragma: no cover - needs a real AWS account
    import boto3

    from custcloud.bedrock import ClaudeFactory, bedrock_model
    from custcloud.credentials import AssumedRole

    parser = argparse.ArgumentParser(description="P3 preflight inside the customer VPC")
    parser.add_argument("--role-arn", required=True)
    parser.add_argument("--external-id", required=True)
    parser.add_argument("--region", default="us-east-1")
    parser.add_argument("--endpoint", choices=["mantle", "runtime"], default="mantle")
    args = parser.parse_args()
    role = AssumedRole(
        boto3.client("sts", region_name=args.region),
        args.role_arn,
        args.external_id,
        "p3-preflight",
    )
    creds = role.get()
    session = boto3.Session(
        creds.access_key, creds.secret_key, creds.session_token, region_name=args.region
    )
    host = (
        f"bedrock-mantle.{args.region}.api.aws"
        if args.endpoint == "mantle"
        else f"bedrock-runtime.{args.region}.amazonaws.com"
    )
    claude = ClaudeFactory(role, args.region, args.endpoint).client()
    checks = [
        check_identity(session.client("sts"), args.role_arn),
        check_private_dns(host),
        check_private_dns(f"sts.{args.region}.amazonaws.com"),
        check_no_egress([("pypi.org", 443), ("api.anthropic.com", 443)]),
        check_bedrock(claude, bedrock_model("claude-haiku-5-5", args.endpoint)),
    ]
    sys.exit(report(checks))
