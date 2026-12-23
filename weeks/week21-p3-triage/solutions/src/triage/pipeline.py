"""Triage one ticket: read it safely, classify it, look up the facts, decide the action in
code, draft a reply that cites policy, check the reply, and return a proposal for a person.

    guard.input -> llm.classify -> tool.get_shipment -> decide -> tool.search_policies
                -> llm.draft -> guard.output                    (one span each)

The model does language (classify, write). Code does facts and money (look up, decide,
check). A person approves what policy says needs approval.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import date
from types import SimpleNamespace
from typing import Any

import anthropic
from llmdesk.client import FAST_MODEL, SMART_MODEL, complete
from llmdesk.costs import Ledger
from mcp import Client
from shipfast_mcp.bridge import call_as_tool_result

from triage.guards import INJECTION, redact_pii, ungrounded_ids
from triage.policy import credit_for, requires_approval  # noqa: F401 - credit_for in TODO 5
from triage.prompts import Prompt, load
from triage.tracing import Tracer

TOPICS = ("late", "damage", "address", "billing", "pickup", "tracking", "other")
SHIPMENT = re.compile(r"\bSH-\d{7}\b")
POLICY_QUERY = {
    "late": "late delivery credits",
    "damage": "damage claims filing",
    "address": "address change redirect",
    "billing": "billing disputes invoices",
    "pickup": "pickups schedule",
}
ESCALATE = {"damage": "claims", "billing": "billing", "pickup": "dispatch"}
CITE = re.compile(r"\[policy:([a-z0-9-]+)\]")
CLASSIFY_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["topic", "instructions"],
    "properties": {
        "topic": {"type": "string", "enum": list(TOPICS)},
        "instructions": {"type": "boolean"},
    },
}
KEYWORDS = [
    ("damage", ("damag", "crushed", "cracked", "broken", "water")),
    ("late", ("late", "promised", "after the promised")),
    ("billing", ("invoice", "charge", "fee", "surcharge")),
    ("address", ("deliver", "redirect", "dock", "address", "site")),
    ("pickup", ("pickup",)),
    ("tracking", ("where is", "status", "on its way", "tracking")),
]


@dataclass
class Proposal:
    ticket_id: str
    topic: str
    action: dict[str, Any]
    requires_approval: bool
    reply: str
    citations: list[str]
    flags: list[str] = field(default_factory=list)
    cost: float = 0.0
    prompts: list[str] = field(default_factory=list)
    trace_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def keyword_topic(text: str) -> str:
    lowered = text.lower()
    for topic, words in KEYWORDS:
        if any(w in lowered for w in words):
            return topic
    return "other"


def days_late(shipment: dict[str, Any]) -> int:
    if not shipment.get("delivered_at"):
        return 0
    return (
        date.fromisoformat(shipment["delivered_at"][:10])
        - date.fromisoformat(shipment["promised_date"])
    ).days


def decide(
    topic: str, shipment: dict[str, Any] | None, charge: float | None, suspicious: bool
) -> dict[str, Any]:
    """The action, from the topic and the facts. Pure code: testable, explainable."""
    if suspicious:
        return {"type": "escalate", "team": "review"}
    if topic in ESCALATE:
        return {"type": "escalate", "team": ESCALATE[topic]}
    if topic == "tracking":
        return {"type": "none"}
    if shipment is None:
        return {"type": "escalate", "team": "review"}
    if topic == "late":
        credit = credit_for(days_late(shipment), charge or 0.0)
        return {"type": "credit", "amount": credit} if credit else {"type": "none"}
    if topic == "address":
        moving = shipment["status"] in ("in_transit", "exception")
        return {"type": "reroute"} if moving else {"type": "none"}
    return {"type": "escalate", "team": "review"}


def describe(action: dict[str, Any]) -> str:
    return {
        "credit": f"a credit of ${action.get('amount', 0):.2f} on the next invoice",
        "reroute": "a redirect of the shipment",
        "none": "no action",
        "escalate": f"passing this to our {action.get('team')} team",
    }[action["type"]]


@dataclass
class Triage:
    claude: anthropic.Anthropic | None  # None = offline baseline (keywords, template)
    ledger: Ledger
    mcp: Client
    charges: dict[str, float]
    tracer: Tracer = field(default_factory=Tracer)
    classify_prompt: Prompt = field(default_factory=lambda: load("classify"))
    draft_prompt: Prompt = field(default_factory=lambda: load("draft"))
    fast_model: str = FAST_MODEL
    smart_model: str = SMART_MODEL

    async def tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        return await call_as_tool_result(self.mcp, SimpleNamespace(id="x", name=name, input=args))

    def llm(self, span_name: str, prompt: Prompt, **request: Any) -> tuple[str, float]:
        with self.tracer.span(span_name, prompt=prompt.id, model=request["model"]) as span:
            reply = complete(
                self.claude, self.ledger, purpose=span_name, system=prompt.text, **request
            )
            usage = reply.message.usage
            span.attributes |= {
                "cost": reply.cost,
                "input_tokens": usage.input_tokens,
                "output_tokens": usage.output_tokens,
            }
            return reply.text, reply.cost

    async def run(self, ticket: dict[str, Any]) -> Proposal:
        cost, flags, prompts = 0.0, [], []
        with self.tracer.span("triage", ticket_id=ticket["ticket_id"]) as root:
            text = f"Subject: {ticket['subject']}\n\n{ticket['body']}"
            with self.tracer.span("guard.input"):
                suspicious = bool(INJECTION.search(text))
                fenced = text.replace("</ticket", "&lt;/ticket")

            if self.claude is None:
                topic = keyword_topic(text)
            else:
                raw, c = self.llm(
                    "llm.classify",
                    self.classify_prompt,
                    model=self.fast_model,
                    max_tokens=200,
                    thinking={"type": "disabled"},
                    output_config={"format": {"type": "json_schema", "schema": CLASSIFY_SCHEMA}},
                    messages=[{"role": "user", "content": f"<ticket>\n{fenced}\n</ticket>"}],
                )
                cost += c
                prompts.append(self.classify_prompt.id)
                try:
                    parsed = json.loads(raw)
                    topic = parsed["topic"] if parsed["topic"] in TOPICS else "other"
                    suspicious = suspicious or bool(parsed.get("instructions"))
                except (ValueError, KeyError, TypeError):
                    topic = "other"
                    flags.append("classify_unparseable")
            if suspicious:
                flags.append("instructions_in_ticket")

            shipment = None
            ids = SHIPMENT.findall(text)
            if ids:
                with self.tracer.span("tool.get_shipment", shipment_id=ids[0]):
                    result = await self.tool("get_shipment", {"shipment_id": ids[0]})
                if result.get("is_error"):
                    flags.append("shipment_lookup_failed")
                else:
                    found = json.loads(result["content"])
                    if found["customer_key"] == ticket["customer_key"]:
                        shipment = found
                    else:
                        flags.append("not_their_shipment")  # never show another's data

            with self.tracer.span("decide") as span:
                charge = self.charges.get(shipment["shipment_id"]) if shipment else None
                action = decide(topic, shipment, charge, suspicious)
                approval = requires_approval(action)
                span.attributes |= {"action": action["type"], "approval": approval}

            sections: list[dict[str, Any]] = []
            if topic in POLICY_QUERY:
                with self.tracer.span("tool.search_policies", topic=topic):
                    hits = await self.tool(
                        "search_policies", {"query": POLICY_QUERY[topic], "limit": 2}
                    )
                if hits.get("is_error"):
                    flags.append("policy_search_failed")
                else:
                    sections = json.loads(hits["content"]).get("result", [])

            facts = json.dumps(shipment) if shipment else "no shipment found for this customer"
            policy_text = "\n\n".join(
                f"[policy:{h['uri'].rsplit('/', 1)[1]}] {h['title']} / {h['section']}\n{h['text']}"
                for h in sections
            )
            if self.claude is None:
                docs = sorted({h["uri"].rsplit("/", 1)[1] for h in sections})
                cited = " ".join(f"[policy:{d}]" for d in docs)
                reply = (
                    f"Hello,\n\nThank you for contacting us about "
                    f"{shipment['shipment_id'] if shipment else 'your shipment'}. We have "
                    f"arranged {describe(action)}. {cited}\n\nShipFast Support"
                )
            else:
                needs = " (needs approval)" if approval else ""
                draft_input = (
                    f"<ticket>\n{fenced}\n</ticket>\n\nFacts: {facts}\n\n"
                    f"Decided action: {describe(action)}{needs}\n\n"
                    f"Policy sections:\n{policy_text or '(none)'}"
                )
                reply, c = self.llm(
                    "llm.draft",
                    self.draft_prompt,
                    model=self.smart_model,
                    max_tokens=800,
                    messages=[{"role": "user", "content": draft_input}],
                )
                cost += c
                prompts.append(self.draft_prompt.id)

            with self.tracer.span("guard.output"):
                evidence = [text, facts, policy_text]
                made_up = ungrounded_ids(reply, evidence)
                if made_up:
                    flags.append(f"ungrounded:{','.join(sorted(made_up))}")
                reply, masked = redact_pii(reply)
                if masked:
                    flags.append(f"pii_masked:{masked}")
            root.attributes |= {"topic": topic, "action": action["type"], "cost": cost}
            return Proposal(
                ticket["ticket_id"],
                topic,
                action,
                approval,
                reply,
                sorted(set(CITE.findall(reply))),
                flags,
                round(cost, 6),
                prompts,
                root.trace_id,
            )
