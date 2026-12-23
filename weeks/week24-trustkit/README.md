# Week 24: trustkit — security controls you can prove

The controls a security reviewer asks about for P3, written so that tests prove them:
pseudonymising personal data before the model sees it, scrubbing secrets from logs and
repositories, a tamper-evident audit log, a threat model checked like code, and a
security questionnaire answered with evidence.

## Setup

```bash
uv sync
uv run pytest -q          # starter: 17 failed, 4 passed
```

## Your TODOs

| TODO | File | What |
|---|---|---|
| 1 | `pii.py` `luhn_ok` | card numbers are only card numbers if the checksum passes |
| 2 | `pii.py` `Pseudonymizer.token` | stable tokens per value, reversible only on your side |
| 3 | `scrub.py` `ScrubFilter.filter` | log records leave without secrets or personal data |
| 4 | `scrub.py` `scan_tree` | find secrets committed to a repository |
| 5 | `audit.py` `AuditChain.verify` | detect changed, deleted, reordered and cut-off entries |
| 6 | `threats.py` `check` | a threat model whose evidence must exist |

`solutions/` mirrors `src/`.

## The security folder

- `security/threats.yaml`: the start of P3's threat model (7 threats). Extend it.
- `security/questionnaire.yaml`: 24 customer questions, unanswered. Answer them for your
  deployment, with evidence.
- `security/data-flow.md`: where P3's data goes, for reviewers.

```bash
uv run trustkit scan .         # also run it on your P3 repo and your bundle
uv run trustkit threats
uv run trustkit questions
```
