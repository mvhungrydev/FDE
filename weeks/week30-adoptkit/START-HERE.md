# Week 30: adoptkit — handover and adoption

(This file holds the exercise instructions. `README.md` is the worked example of a
handover README, and `adoptkit handover` checks it, so it must not contain to-do markers.)

```bash
uv sync
uv run pytest -q             # starter: 7 failed
uv run adoptkit report       # after TODOs 1-3: four weeks of pilot adoption
uv run adoptkit handover     # after TODOs 4-5: "ready to hand over"
```

| TODO | File | What |
|---|---|---|
| 1 | `adoption.py` `weekly` | handlers, decisions, coverage and median hours per week |
| 2 | `adoption.py` `overridden` | when a handler did not accept the desk's proposal |
| 3 | `adoption.py` `overrides` | override rate per handler, and who to talk to |
| 4 | `handover.py` `check_docs` | the handover documents are complete |
| 5 | `handover.py` `check_demo` | the 10-minute demo plan follows the rules |

`solutions/` mirrors `src/`. `data/events.jsonl` is four invented pilot weeks; replace it
with your desk's decision log. `docs/engagement-postmortem.md` is the postmortem outline.
