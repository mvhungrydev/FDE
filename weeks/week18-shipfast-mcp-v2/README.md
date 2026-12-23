# Week 18: shipfast-mcp v0.2 — production MCP

Week 17's server, now ready for real users: Streamable HTTP, OAuth bearer tokens,
per-person access to customers, one destructive action with confirmation, an audit log,
rate limits, and a container image.

## Setup

```bash
uv sync                      # needs your llmdesk repo tagged v0.1.0 (Week 12)
uv run pytest -q             # starter: 34 failed, 22 passed
```

The tests start real HTTP servers on free local ports, with a pretend identity provider
(`tests/tokens.py`) that signs tokens with a key made for each test.

## Your TODOs

| TODO | File | What |
|---|---|---|
| 1 | `auth.py` `_key_for` | cache the IdP's keys; refetch on an unknown key id, at most once a minute |
| 2 | `auth.py` `verify_token` | check algorithm, signature, issuer, audience, expiry; map claims |
| 3 | `access.py` `caller_from_claims` | IdP groups and claims to "which customers can this person see" |
| 4 | `audit.py` `call` | one audit line per call, whatever happens |
| 5 | `ratelimit.py` `take` | a token bucket per person |
| 6 | `server.py` `visible_shipment` | hidden must look exactly like missing |
| 7 | `server.py` `confirm_hold` | authorize first, then ask the user |
| 8 | `server.py` `hold_shipment` | act only on a confirmed answer, and re-check first |
| 9 | `connector.py` `connector_request` | the Messages API MCP connector, read tools only |

The starter already works for TODOs 3–5 in a safe, useless way (nobody sees anything,
nothing is logged, nothing is limited), so the rest of the server runs while you work.
`solutions/` mirrors `src/`.

## Run it locally over HTTP

```bash
mkdir -p .dev && uv run python tools/dev_tokens.py > .dev/env.sh   # a local key pair and three people's tokens
source .dev/env.sh
uv run shipfast-mcp-http                          # http://127.0.0.1:8000/mcp (PORT, HOST)
curl -i -X POST http://127.0.0.1:8000/mcp         # 401, with where to get a token
```

People in the dev tokens: `dana` (ShipFast-Ops, read and write), `ray` (ShipFast-Ops,
read only), `mia` (Waco Medical Supply's own staff, read only, sees one customer).

Stdio still works (`uv run shipfast-mcp`), as the local operator with full access.

## Configuration

| Variable | Meaning |
|---|---|
| `SHIPFAST_ISSUER` | the IdP's issuer, exactly as it appears in tokens' `iss` |
| `SHIPFAST_RESOURCE_URL` | this server's canonical public URL, ending in `/mcp`; tokens' `aud` must equal it |
| `SHIPFAST_JWKS_URL` or `SHIPFAST_JWKS_FILE` | where the IdP's public keys are |
| `SHIPFAST_STATE_KEYS` | comma-separated secrets shared by every instance (first one seals); see the lesson on scaling |
| `SHIPFAST_AUDIT_LOG` | a file path; unset = stderr (right for containers: the platform collects it) |

## Container

`Dockerfile` builds a slim image that runs as a non-root user and answers `/healthz`.
Run `uv lock` first so `uv.lock` exists. The Dockerfile was not built in the author's
environment (no Docker daemon there): build and run it yourself as part of the week.
