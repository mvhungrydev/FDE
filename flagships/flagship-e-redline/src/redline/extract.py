"""What the model returns, validated with Pydantic and then cited against the contract."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from redline.cite import Span, locate

# A subset of CUAD's 41 clause categories, by their CUAD names.
ClauseType = Literal[
    "Governing Law",
    "Cap On Liability",
    "Uncapped Liability",
    "Notice Period To Terminate Renewal",
    "Non-Compete",
]


class Extracted(BaseModel):
    clause_type: ClauseType
    quote: str = Field(min_length=10, description="exact text copied from the contract")
    value: str | None = Field(None, description="the key term: a state, months, days")


class Finding(BaseModel):
    clause_type: ClauseType
    quote: str
    value: str | None
    start: int
    end: int


def cite(raw: list[dict[str, Any]], text: str) -> tuple[list[Finding], list[str]]:
    """Valid, located findings, and the reasons the others were rejected."""
    findings, rejected = [], []
    for i, item in enumerate(raw):
        try:
            e = Extracted.model_validate(item)
        except ValidationError as error:
            rejected.append(f"#{i}: {error.errors()[0]['msg']}")
            continue
        span: Span | None = locate(e.quote, text)
        if span is None:
            rejected.append(f"#{i} {e.clause_type}: quote not found in the contract")
            continue
        findings.append(
            Finding(
                clause_type=e.clause_type,
                quote=text[span.start : span.end],
                value=e.value,
                start=span.start,
                end=span.end,
            )
        )
    return findings, rejected
