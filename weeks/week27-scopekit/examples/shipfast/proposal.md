# Drafted replies for where-is-my-order tickets

## Problem
A third of ShipFast's 18,000 monthly tickets ask where an order is. Agents spend a median of
six minutes on each, most of it copying tracking numbers into carrier sites.

## Who it is for
ShipFast support agents and team leads. Customers see faster replies; nothing is sent without
an agent's review.

## Success metrics
- Handle time on in-scope tickets: from 6 minutes to 2.5 by 31 March 2027 (owner: Priya Raman).
- CSAT on in-scope tickets stays at or above 4.1 (guardrail).
- Wrong promises stay at zero in the weekly sample of 100 replies (guardrail, owner: Leo Park).

## First version
In 5 weeks: a draft reply on every where-is-my-order ticket for carriers with an API, built
from live tracking data, shown to the agent inside the helpdesk. Agents edit and send.

## Not in scope
Carriers without an API, credits and refunds, sending without review, other ticket types.

## Risks and assumptions
We assume carrier tracking data is accurate enough to answer from. Agents may approve drafts
without reading them; the weekly sample measures this. Everything runs in ShipFast's AWS
account and uses Bedrock through the existing VPC endpoint.

## Plan and cost
Weeks 1–2: tracking lookup and draft prompt, evaluated on 300 past tickets. Weeks 3–4: helpdesk
integration in staging, team-lead trial. Week 5: ten agents in production. Build cost
$60,000–$90,000; running cost about $0.02–$0.05 per ticket. Payback takes 5 to 16 months; the
first two weeks measure time saved so we know which end is true.

## What we need from you
A named owner for the weekly review, helpdesk API credentials for staging, 300 past tickets
with replies, and an hour a week with Priya.
