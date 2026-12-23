# P4 incident drills

Run each drill in the customer account's staging environment, with the on-call person not
told which drill or when. Record every event's time in `drills/<date>-<drill>.yaml` and
score it with `p4ops drill <file>`.

| Drill | How to inject the fault | Should fire | Runbook |
|---|---|---|---|
| Bad release | Deploy a task definition whose prompt id does not exist in the lock file | p3-error-budget-fast-burn | error-budget-fast-burn |
| Endpoint broken | Remove the app security group from the bedrock-mantle endpoint's allowed sources (Terraform branch) | p3-bedrock-probe-failed | bedrock-probe-failed |
| Quiet quality drop | Deploy a draft prompt that drops the escalation rules; no errors | p3-golden-accuracy-drop | golden-accuracy-drop |
| Slow tool | Add a 6 s sleep to shipfast-mcp's get_shipment in staging | p3-latency-p95 | latency-p95 |
