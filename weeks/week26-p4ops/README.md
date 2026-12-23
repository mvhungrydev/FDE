# P4 (Week 26): p4ops — operating P3 in the customer account

The operations half of P4: a rollback you can run on ECS, runbooks checked like code
against the alerts that page, and incident drills scored on time to detect, acknowledge
and mitigate, with a postmortem skeleton filled in from the timeline.

## Setup

```bash
uv sync
uv run pytest -q          # starter: 10 failed, 1 passed
```

ECS and SSM are stubbed with botocore's Stubber; no AWS account is needed for the tests.

## Your TODOs

| TODO | File | What |
|---|---|---|
| 1 | `rollback.py` `Rollback.target` | the last known-good revision, never a newer one |
| 2 | `rollback.py` `Rollback.run` | update, wait for a steady deployment, fail clearly |
| 3 | `runbooks.py` `check` | every alert has one complete, recent runbook |
| 4 | `drill.py` `measure` | detect, acknowledge and mitigate times |
| 5 | `drill.py` `postmortem` | a blameless skeleton with the timeline |

`solutions/` mirrors `src/`. The rest of P4 (Terraform for everything, traces from ticket
to approved action, the cost dashboard, the recorded walkthrough) is listed in the
Week 26 tab.

## Files

- `alerts.yaml`: every alert P3 raises (from Week 25).
- `runbooks/`: five runbooks covering all six alerts. `uv run p4ops runbooks` checks them.
- `drills/README.md`: four drills: how to inject each fault and what should fire.
- `scripts/`: what the runbooks tell on-call to run.
