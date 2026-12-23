# brightline: Week 10 starter

Brightline Facilities runs HVAC, elevator and fire-safety maintenance across Dallas,
Fort Worth and Plano. Their data lives in a CRM, a work-order database and a billing
system, and their staff sign in with the company's identity provider. This week you
join those systems up behind one **ontology**: the objects, links and actions the
dispatchers actually think in.

## Setup (Mac or WSL)

```bash
uv sync
uv run pytest -q          # starter: 67 failed, 17 passed
```

## Your eight TODOs

| TODO | File | What | Tests |
| --- | --- | --- | --- |
| 1 | `webhooks.py` `verify` | timestamp tolerance, any-secret match, constant-time compare | `test_webhooks.py` |
| 2 | `webhooks.py` `Inbox.accept` | store each event id once | `test_webhooks.py` |
| 3 | `cdc.py` `Replica.apply` | last-writer-wins by lsn, tombstones | `test_cdc.py` |
| 4 | `oidc.py` `verify_token` | pinned alg, kid lookup, claims, nonce | `test_oidc.py` |
| 5 | `er.py` `blocking_keys` | zip, phone and name-prefix keys | `test_er.py` |
| 6 | `er.py` `resolve` | greedy one-to-one matching plus a review band | `test_er.py` |
| 7 | `ontology.py` `AssignTechnician.check` | open order, right skill, same region | `test_ontology.py`, `test_app.py` |
| 8 | `ontology.py` `CloseWorkOrder.check` | assigned only, with a real resolution | `test_ontology.py` |

`solutions/` has a finished copy of each file. Try first; open it to check, not to start.

## When the tests pass

```bash
uv run python tools/er_report.py   # blocking and matching quality on 3,000 x 3,000 accounts
uv run python tools/demo.py        # webhook -> ontology -> SSO user -> audited action
```
