"""Lint IAM policy documents before they reach the customer's security team.

Catches the mistakes reviewers reject most often in cross-account AI deployments:
- a role that trusts another account with no ExternalId (the confused-deputy problem)
- a trust that names a whole account root without conditions
- "Action": "*" or service-wide wildcards
- Bedrock invoke permissions on "Resource": "*" instead of specific models
- an endpoint policy open to any principal with no account condition
"""

from __future__ import annotations

import json
from pathlib import Path
from string import Template
from typing import Any


def _list(value: Any) -> list:
    return value if isinstance(value, list) else [value]


def statements(policy: dict[str, Any]) -> list[dict[str, Any]]:
    return _list(policy.get("Statement", []))


def lint_trust(policy: dict[str, Any], own_account: str) -> list[str]:
    """Problems in a role's trust policy. own_account is the customer's account id."""
    problems = []
    for i, st in enumerate(statements(policy)):
        if st.get("Effect") != "Allow":
            continue
        principal = st.get("Principal", {})
        aws = _list(principal.get("AWS", [])) if isinstance(principal, dict) else [principal]
        if "*" in aws:
            problems.append(f"statement {i}: trusts any AWS principal")
            continue
        foreign = [p for p in aws if f":{own_account}:" not in str(p) and p != own_account]
        conditions = st.get("Condition", {})
        has_external = any("sts:ExternalId" in block for block in conditions.values())
        if foreign and not has_external:
            problems.append(f"statement {i}: trusts {', '.join(foreign)} without sts:ExternalId")
    return problems


def lint_permissions(policy: dict[str, Any]) -> list[str]:
    """Problems in an identity or endpoint policy."""
    problems = []
    for i, st in enumerate(statements(policy)):
        if st.get("Effect") != "Allow":
            continue
        actions = _list(st.get("Action", []))
        resources = _list(st.get("Resource", []))
        if "*" in actions:
            problems.append(f"statement {i}: Action is *")
        problems += [
            f"statement {i}: service-wide wildcard {a}"
            for a in actions
            if isinstance(a, str) and a.endswith(":*")
        ]
        invoke = [
            a
            for a in actions
            if a
            in (
                "bedrock:InvokeModel",
                "bedrock:InvokeModelWithResponseStream",
                "bedrock-mantle:CreateInference",
            )
        ]
        if invoke and "*" in resources:
            problems.append(f"statement {i}: {invoke[0]} on Resource * (name the models)")
        if st.get("Principal") in ("*", {"AWS": "*"}) and not st.get("Condition"):
            problems.append(f"statement {i}: any principal, with no condition")
    return problems


def load(path: Path, **values: str) -> dict[str, Any]:
    """Read a policy file, filling ${placeholders} the way Terraform's templatefile does."""
    return json.loads(Template(path.read_text()).substitute(values))
