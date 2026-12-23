# Week 28: claimdesk — the five-day prototype

The capstone's first working version: auto glass claims arriving by email are extracted,
checked against the policy and the claim history, routed, and decided by a named handler
on a plain demo screen.

## Setup

```bash
uv sync
uv run pytest -q              # starter: 10 failed, 1 passed
uv run claimdesk demo         # after the TODOs: four sample claims and their routes
uv run claimdesk serve        # the demo screen on http://127.0.0.1:8000
```

To extract with Claude instead of the regex baseline: `uv sync --extra claude`, set
`ANTHROPIC_API_KEY`, then `uv run claimdesk serve --claude`. The tests never call a model.

## Your TODOs

| TODO | File | What |
|---|---|---|
| 1 | `policy.py` `cover_problems` | is a glass loss on this date covered? |
| 2 | `extract.py` `parse` | validate what the model returned; trust nothing |
| 3 | `checks.py` `check` | the checks a handler does by hand |
| 4 | `route.py` `route` | decline review, SIU, handler or fast track |
| 5 | `approve.py` `decide` | a named person decides; every change has a note |

`solutions/` mirrors `src/`.

## Data (all invented)

- `data/policies.csv`: the policy warehouse export.
- `data/claims_api.json`: the claims system's history.
- `data/inbox/`: four FNOL emails with OCR'd invoices and quotes.
- `docs/demo-day.md`: the day 5 script, questions and feedback write-up.
