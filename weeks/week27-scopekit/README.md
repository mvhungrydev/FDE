# Week 27: scopekit — discovery to a one-page proposal

Discovery notes, success metrics, a sizing in ranges and a one-page proposal, each checked
like code before anything goes to the customer.

## Setup

```bash
uv sync
uv run pytest -q                                 # starter: 13 failed
uv run scopekit check examples/shipfast          # after the TODOs: "ready to send"
```

## Your TODOs

| TODO | File | What |
|---|---|---|
| 1 | `notes.py` `parse` | read tagged lines (FACT, ASSUME, RISK, ASK, QUOTE, DECIDE) |
| 2 | `notes.py` `check` | sources, enough facts, a decision, an open question |
| 3 | `metrics.py` `check` | baseline, direction, target, measurement, owner, date |
| 4 | `sizing.py` `size` | low and high cases, net per year, payback |
| 5 | `proposal.py` `check` | sections, one page, metrics named, six weeks, scope, no vague words |

`solutions/` mirrors `src/`.

## Files

- `examples/shipfast/`: a complete worked example (two calls, metrics, sizing, proposal).
- `templates/claims-desk/`: empty files for the capstone. Copy to `capstone/` and fill them
  in from your three recorded discovery calls. `scopekit check capstone` must pass before
  you send the proposal.
