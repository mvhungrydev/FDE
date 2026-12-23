---
alerts: [p3-error-budget-fast-burn]
severity: page
owner: p3-oncall
reviewed: 2026-12-21
---
# P3 is failing tickets fast

## Symptoms
The fast-burn alert fired: more than 14.4 times the normal error rate over the last hour
and the last 5 minutes (or 6 times over 6 hours and 30 minutes). Tickets are not getting
proposals.

## Impact
Support agents see tickets with no proposal and must triage by hand. No customer sees a
wrong reply: failed tickets produce nothing.

## Diagnose
1. Dashboard: is the failure on every step or one? Open a failed `triage` trace from the
   last 15 minutes (filter `p3.outcome = error`) and read the exception on the root span.
2. Did a release happen in the last hour? Check the ECS service events and the canary log.
3. Is Bedrock reachable? Run `scripts/preflight.sh` and read the "bedrock call" line.

## Mitigate
- A release in the last hour: roll back with `scripts/rollback.sh "fast burn after release"`.
- Bedrock unreachable: follow the Bedrock probe runbook.
- Neither: pause the queue consumer so tickets wait instead of failing, then escalate.

## Verify
The error rate on the dashboard is back under 1% for 15 minutes, and a new ticket gets a
proposal with a complete trace.

## Escalate
After 30 minutes without mitigation: the P3 engineering lead, then the customer's cloud
on-call (Sam Ortiz's team) if the VPC endpoints or IAM are involved.
