# Claims desk handover kit (adoptkit)

Measures whether the claims desk is being used and checks that the insurer can run it
without you. The files under `docs/` are a worked example for the claims desk: rewrite
them for your own deployment.

## What it does

`adoptkit report` reads the desk's decision log and prints weekly adoption: active
handlers, decisions, the share of all glass claims that went through the desk, median
hours from email to decision, and each handler's override rate.

`adoptkit handover` checks the handover documents and the 10-minute demo plan.

## How to run it

```bash
uv sync
uv run adoptkit report
uv run adoptkit handover
```

## How to roll back

Adoptkit only reads files. To roll back the claims desk itself, see `docs/operations.md`.

## Who to call

The claims desk product owner (head of claims) for questions about use; the insurer's
cloud team for the platform; the vendor engineer listed in `docs/operations.md` until the
support period ends.
