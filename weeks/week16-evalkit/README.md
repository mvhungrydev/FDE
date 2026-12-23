# evalkit: Week 16 starter

"It seems better" is not evidence. This week you build the tools that turn opinions
about an AI system into numbers you can defend: deterministic checks, an LLM judge,
proof that the judge agrees with people, pairwise comparison that controls for
position bias, a bootstrap interval to tell real differences from luck, and a gate
that fails CI when quality drops.

The data: two systems' answers to Week 14's 32 knowledge-base questions
(`data/answers.jsonl`), with the contexts each retriever really returned, labelled by
a person for correctness and faithfulness.

## Setup (Mac or WSL)

```bash
uv sync
uv run pytest -q          # starter: 12 failed, 2 passed (no API key needed)
```

`llmdesk` (Week 12) installs from your GitHub repo at tag v0.1.0.

## Your six TODOs

| TODO | File | What |
| --- | --- | --- |
| 1 | `checks.py` `check` | deterministic pass/fail rules |
| 2 | `judge.py` `judge_prompt` | the judge's input, clearly separated |
| 3 | `agreement.py` `cohen_kappa` | agreement beyond chance |
| 4 | `pairwise.py` `decide` | count a win only when both orders agree |
| 5 | `stats.py` `bootstrap_diff` | a 95% interval for B minus A |
| 6 | `gate.py` `check_gate` | fail CI when a metric drops below baseline |

## Commands

```bash
uv run evalkit checks
uv run evalkit compare                                   # on the human labels
uv run evalkit judge --system A --record                 # live; then replays for free
uv run evalkit judge --system B --record
uv run evalkit judge --system B --model claude-sonnet-5-5 --record
uv run evalkit pairwise --record
uv run evalkit compare --source judge
uv run evalkit gate --system B
```
