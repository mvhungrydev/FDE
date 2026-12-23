---
alerts: [p3-golden-accuracy-drop]
severity: page
owner: p3-oncall
reviewed: 2026-12-21
---
# Answers got worse

## Symptoms
The daily golden sample scored below 95% action accuracy. No errors, so nothing else fired.

## Impact
Proposals may pick the wrong action. Agents review every proposal, but busy agents may
approve wrong credits or miss escalations.

## Diagnose
1. Which topics dropped? Compare today's golden report with last week's, by topic.
2. What changed: a prompt version, a model id, P3 code, or the policies P3 searches?
3. Read three failing golden tickets' traces end to end.

## Mitigate
Roll back the change with `scripts/rollback.sh "golden accuracy drop"`. For a prompt-only
change, deploy the previous prompt id from the lock file. Tell the head of support which
tickets since the change need a second look.

## Verify
Re-run the golden sample: back at or above the agreed accuracy.

## Escalate
The P3 engineering lead the same day; the head of support if any wrong credit went out.
