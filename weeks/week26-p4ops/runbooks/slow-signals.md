---
alerts: [p3-error-budget-slow-burn, p3-cost-per-ticket-spike]
severity: ticket
owner: p3-oncall
reviewed: 2026-12-21
---
# Slow burns: a steady trickle of errors, or creeping cost

## Symptoms
A ticket was opened: the error budget is being spent faster than planned over days, or
cost per ticket is 50% above its 7-day average.

## Impact
No immediate harm. Left alone, the month's SLO or budget will be missed.

## Diagnose
Errors: group failed traces by exception type for the last 3 days. Cost: break cost down
by step and model; look for longer prompts, retries, or a model change.

## Mitigate
Fix in the next release. For cost, check prompt caching on the draft prompt (Week 21).

## Verify
The burn rate is below 1 over the following 3 days; cost per ticket back to normal.

## Escalate
Raise at the weekly P3 review.
