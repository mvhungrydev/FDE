# Week 29: claimprod — the production build

Evals on a golden set with a release gate, decision letters for the customer's new
compliance rule, and a security sign-off checked like code. It builds on your Week 28
claimdesk, installed from your GitHub repo.

## Setup

Push your finished Week 28 claimdesk to `github.com/mvhungrydev/claimdesk` and tag it
`v0.1.0` (or change the source in `pyproject.toml` to a local path while you work):

```bash
uv sync
uv run pytest -q             # starter: 10 failed
uv run claimprod eval        # the regex baseline: fails the gate, as it should
uv run claimprod signoff     # after TODO 6: "pass"
```

`uv run claimprod eval --claude` runs the golden set through Claude (`uv sync --extra
claude` in claimdesk first, and an API key or Bedrock access).

## Your TODOs

| TODO | File | What |
|---|---|---|
| 1 | `evals.py` `score_fields` | per-field accuracy; failures count as wrong |
| 2 | `evals.py` `severity` | which routing mistakes are critical |
| 3 | `evals.py` `gate` | why this build may not ship |
| 4 | `letters.py` `business_days_after` | the 15-business-day deadline |
| 5 | `letters.py` `letter` | decline and reduction letters that cite the wording |
| 6 | `signoff.py` `check` | the security sign-off rules |

`solutions/` mirrors `src/`.

## Files

- `data/golden.jsonl`: eight labelled emails (grow it to 50 this week).
- `data/wording.md`: the invented policy wording the letters cite.
- `thresholds.yaml`: the release gate agreed with the head of claims.
- `security/`: the sign-off and its evidence.
