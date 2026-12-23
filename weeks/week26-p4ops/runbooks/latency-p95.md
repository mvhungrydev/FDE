---
alerts: [p3-latency-p95]
severity: page
owner: p3-oncall
reviewed: 2026-12-21
---
# P3 is slow

## Symptoms
95th-percentile time to proposal has been above 8 seconds for 15 minutes.

## Impact
Agents wait for proposals; the queue grows.

## Diagnose
1. Dashboard: which span's p95 grew? (`llm.draft`, `tool.get_shipment`, ...)
2. Model spans slow: check Bedrock latency in CloudWatch and whether throttling retries
   appear in the SDK spans.
3. Tool spans slow: check shipfast-mcp's own dashboard.

## Mitigate
Throttling: lower the worker concurrency. A slow release: `scripts/rollback.sh "latency"`.

## Verify
p95 back under 8 seconds for 30 minutes.

## Escalate
The P3 engineering lead if not mitigated within an hour.
