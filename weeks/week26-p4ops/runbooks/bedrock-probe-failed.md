---
alerts: [p3-bedrock-probe-failed]
severity: page
owner: p3-oncall
reviewed: 2026-12-21
---
# The synthetic Bedrock probe is failing

## Symptoms
The one-token probe through the VPC endpoint has failed three minutes in a row.

## Impact
Every model call will fail: no proposals until Bedrock is reachable again.

## Diagnose
1. Run `scripts/preflight.sh`. Which check fails: private DNS, identity, or the call?
2. Private DNS shows public addresses: the interface endpoint or its private DNS setting
   changed. Check the endpoint in the VPC console and CloudTrail for recent changes.
3. The call fails with AccessDenied: the app role or the endpoint policy changed.
4. The call times out: check the endpoint security group and the AWS Health Dashboard for
   Bedrock in the region.

## Mitigate
Revert the infrastructure change with Terraform (never by hand in the console). If AWS has
an outage, pause the queue consumer and tell the head of support.

## Verify
`scripts/preflight.sh` passes, and the probe has succeeded for 5 minutes.

## Escalate
The customer's cloud team owns the VPC endpoints and IAM; contact them at once if any
changed. AWS Support if Bedrock itself is unavailable.
