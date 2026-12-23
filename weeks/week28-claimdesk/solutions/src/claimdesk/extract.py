"""Turn an FNOL email into a Claim.

A model returns a dict of fields; `parse` validates it and never trusts it. Two models
come with the prototype: `RegexModel`, the dumb baseline any model must beat, and
`ClaudeModel`, which uses tool use to force the same fields.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Protocol

from claimdesk.models import Claim

FIELDS = {
    "policy_id": {"type": "string", "description": "policy number, like AU-10021"},
    "loss_date": {"type": "string", "description": "date the damage happened, YYYY-MM-DD"},
    "damage": {"type": "string", "description": "what glass was damaged, in a few words"},
    "amount": {"type": "number", "description": "total in USD from the invoice or quote"},
    "document": {"type": "string", "enum": ["invoice", "quote"]},
    "vin": {"type": ["string", "null"], "description": "vehicle VIN if shown, else null"},
    "vendor": {"type": ["string", "null"], "description": "glass company name, else null"},
}
REQUIRED = ("policy_id", "loss_date", "damage", "amount", "document")
POLICY_ID = re.compile(r"^AU-\d{5}$")


class ExtractionError(ValueError):
    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


class Model(Protocol):
    def __call__(self, email: str, notice_date: date) -> dict[str, Any]: ...


def parse(raw: dict[str, Any], notice_date: date) -> Claim:
    """Validate the model's fields. Collect every problem, then raise once."""
    # amount a positive number, document invoice|quote; ExtractionError with all problems
    problems = [f"missing {name}" for name in REQUIRED if raw.get(name) in (None, "")]
    if problems:
        raise ExtractionError(problems)
    policy_id = str(raw["policy_id"]).strip().upper()
    if not POLICY_ID.match(policy_id):
        problems.append(f"policy id {raw['policy_id']!r} is not like AU-12345")
    loss_date = None
    try:
        loss_date = date.fromisoformat(str(raw["loss_date"]))
    except ValueError:
        problems.append(f"loss date {raw['loss_date']!r} is not YYYY-MM-DD")
    if loss_date and loss_date > notice_date:
        problems.append(f"loss date {loss_date} is after the notice date {notice_date}")
    amount = raw["amount"]
    if isinstance(amount, bool) or not isinstance(amount, int | float) or amount <= 0:
        problems.append(f"amount {amount!r} is not a positive number")
    if raw["document"] not in ("invoice", "quote"):
        problems.append(f"document {raw['document']!r} is not invoice or quote")
    if problems:
        raise ExtractionError(problems)
    assert loss_date is not None
    return Claim(
        policy_id,
        loss_date,
        notice_date,
        str(raw["damage"]),
        float(amount),
        raw["document"],
        raw.get("vin") or None,
        raw.get("vendor") or None,
    )


def notice_date_of(email: str) -> date:
    match = re.search(r"^Date:\s*(\d{4}-\d{2}-\d{2})", email, re.MULTILINE)
    if not match:
        raise ExtractionError(["email has no Date: header"])
    return date.fromisoformat(match[1])


class RegexModel:
    """The baseline. It handles the emails it was written for and little else."""

    def __call__(self, email: str, notice_date: date) -> dict[str, Any]:
        def find(pattern: str) -> str | None:
            match = re.search(pattern, email, re.IGNORECASE)
            return match[1] if match else None

        total = find(r"Total\s+USD\s+([\d,]+\.\d{2})")
        day_month = find(r"on (?:the )?(\d{1,2} [A-Z][a-z]+|[A-Z][a-z]+ \d{1,2})\b")
        loss = None
        if day_month:
            for fmt in ("%d %B %Y", "%B %d %Y"):
                try:
                    loss = datetime.strptime(f"{day_month} {notice_date.year}", fmt).date()
                    break
                except ValueError:
                    continue
        return {
            "policy_id": find(r"\b(AU-\d{5})\b"),
            "loss_date": loss.isoformat() if loss else None,
            "damage": find(r"(windscreen|windshield|side window|door glass)"),
            "amount": float(total.replace(",", "")) if total else None,
            "document": "quote" if re.search(r"\bquote\b", email, re.I) else "invoice",
            "vin": find(r"VIN\s+([A-HJ-NPR-Z0-9]{17})"),
            "vendor": find(r"\(OCR\) ---\n(.+?)\s{2,}"),
        }


class ClaudeModel:  # pragma: no cover - needs an API key or Bedrock access
    """Claude with a forced tool call, so the reply is always the same fields."""

    def __init__(self, client: Any, model: str = "claude-haiku-5-5"):
        self.client, self.model = client, model

    def __call__(self, email: str, notice_date: date) -> dict[str, Any]:
        reply = self.client.messages.create(
            model=self.model,
            max_tokens=500,
            system=(
                "You read first notice of loss emails for auto glass claims. Record only "
                "what the email and attachment say. Use null for anything not stated. "
                f"The email arrived on {notice_date}; use that year for dates without one."
            ),
            tools=[
                {
                    "name": "record_claim",
                    "description": "Record the claim's fields",
                    "input_schema": {
                        "type": "object",
                        "properties": FIELDS,
                        "required": list(REQUIRED),
                    },
                }
            ],
            tool_choice={"type": "tool", "name": "record_claim"},
            messages=[{"role": "user", "content": email}],
        )
        return next(b.input for b in reply.content if b.type == "tool_use")


def extract(email: str, model: Model) -> Claim:
    notice = notice_date_of(email)
    return parse(model(email, notice), notice)
