# Flagship D: Supply Chain War Room — starter

The correctness core of a disruption desk: a supply network model, a rerouting optimiser
(a minimum-cost flow solved with OR-Tools), scenario comparison, the agent's tool, and
the check that every number the agent says came from a tool.

```bash
uv sync
uv run pytest -q                 # starter: 8 failed, 2 passed
uv run warroom scenario LGB      # after the TODOs: the Long Beach closure plan
uv run warroom eval              # every scenario's answer still proved
```

| TODO | File | What |
|---|---|---|
| 1 | `network.py` `cut_off` | who can no longer be supplied at all |
| 2 | `optimise.py` `solve` | the LP: lanes, suppliers, plants, DCs, demand |
| 3 | `optimise.py` `compare` | what the disruption changed |
| 4 | `tools.py` `ungrounded` | numbers the agent made up |
| 5 | `evals.py` `check` | the agent's plan against the proved one |

`network.yaml` is a synthetic company; `scenarios.yaml` holds five proved scenarios.
`solutions/` mirrors `src/`.
