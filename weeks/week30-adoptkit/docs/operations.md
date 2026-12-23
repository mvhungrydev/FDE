# Claims desk: operations

## Alerts
Six alerts page or open tickets: error budget fast and slow burn, slow decisions, golden
accuracy drop, cost per claim spike, and the Bedrock probe.

## Runbooks
One runbook per alert in `runbooks/` in the claimdesk repository. Each lists symptoms,
impact, diagnosis, mitigation, verification and escalation. Roll back with
`scripts/rollback.sh` and a reason.

## Changing thresholds
The fast-track limit and the release gate live in configuration. Change them by pull
request, approved by the head of claims, and re-run the golden set before release.

## Cost
Cost per claim is on the claims desk dashboard, with a monthly projection. The vendor
engineer (Mike) supports the desk until 31 March 2027.
