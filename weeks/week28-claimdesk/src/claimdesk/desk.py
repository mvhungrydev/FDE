"""Ties the pieces together: email in, case out, decision recorded."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from claimdesk.approve import Decision, decide, proposed_payout
from claimdesk.checks import Finding, check
from claimdesk.claims_api import ClaimsAPI
from claimdesk.extract import ExtractionError, Model, extract
from claimdesk.models import Claim
from claimdesk.policy import PolicyStore
from claimdesk.route import route


@dataclass
class Case:
    ref: str
    email: str
    claim: Claim | None = None
    findings: list[Finding] = field(default_factory=list)
    route: str = "handler"
    proposed: float = 0.0
    problems: list[str] = field(default_factory=list)  # extraction problems
    decision: Decision | None = None


class Desk:
    def __init__(self, model: Model, policies: PolicyStore, claims: ClaimsAPI, clock=datetime.now):
        self.model, self.policies, self.claims, self.clock = model, policies, claims, clock
        self.cases: dict[str, Case] = {}

    def receive(self, ref: str, email: str) -> Case:
        case = Case(ref, email)
        try:
            case.claim = extract(email, self.model)
        except ExtractionError as error:
            case.problems = error.problems  # a handler keys it in
        if case.claim:
            case.findings = check(case.claim, self.policies, self.claims)
            case.route = route(case.findings, case.claim.amount)
            if case.route != "decline_review":  # never propose paying an uncovered loss
                policy = self.policies.get(case.claim.policy_id)
                case.proposed = proposed_payout(case.claim, policy)
        self.cases[ref] = case
        return case

    def decide(self, ref: str, handler: str, **kwargs) -> Decision:
        case = self.cases[ref]
        case.decision = decide(ref, case.route, case.proposed, handler, self.clock(), **kwargs)
        return case.decision
