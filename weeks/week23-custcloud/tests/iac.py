"""Read Terraform files as data, so tests can check what the infrastructure promises."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import hcl2

ROOT = Path(__file__).resolve().parents[1] / "terraform"


def clean(value: Any) -> Any:
    """python-hcl2 keeps HCL's quotes on strings and keys; strip them."""
    if isinstance(value, str) and len(value) >= 2 and value[0] == value[-1] == '"':
        return value[1:-1]
    if isinstance(value, dict):
        return {clean(k): clean(v) for k, v in value.items() if k != "__is_block__"}
    if isinstance(value, list):
        return [clean(v) for v in value]
    return value


def blocks(folder: str, kind: str) -> list[tuple[str, str, dict]]:
    """Every (type, name, body) of one kind ("resource", "data") in a module."""
    found = []
    for path in sorted((ROOT / folder).glob("*.tf")):
        for group in clean(hcl2.load(path.open())).get(kind, []):
            for type_, named in group.items():
                for name, body in named.items():
                    found.append((type_, name, body))
    return found


def module(folder: str) -> dict[str, list]:
    merged: dict[str, list] = {}
    for path in sorted((ROOT / folder).glob("*.tf")):
        for key, value in clean(hcl2.load(path.open())).items():
            if not key.startswith("__"):
                merged.setdefault(key, []).extend(value)
    return merged
