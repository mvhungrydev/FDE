# Week 18 — MCP II: production MCP

**Phase 3 · Week 18 of 30 · about 14 hours**

Last week's server trusts whoever launched it. That is right for stdio on your own laptop, and wrong for anything else. This week shipfast-mcp becomes a service: other people reach it over HTTPS, each with their own sign-in, each seeing only the customers they are allowed to see. It gets its first action that changes the world (putting a shipment on hold), which asks the user to confirm. Every call is audited and rate-limited, and it runs as several instances behind a load balancer.

This is the week where FDE work on MCP gets real. A customer's security team will not ask whether your tools are clever. They will ask who can call them, what a caller can see, what gets logged, and what stops the model doing something nobody asked for. By Friday you can answer each question with code and a test.

**By the end of the week you can:**

- run an MCP server as an OAuth 2.1 resource server, and explain each check you make on a token
- give each caller their own view of the data, without leaking what they cannot see
- add a destructive tool that asks the user to confirm, and explain what that confirmation does and does not prove
- audit and rate-limit every call
- run the server as several instances, and know the one setting that breaks that if you forget it
- let Claude's API call your deployed server directly with the MCP connector

**Versions used.** MCP specification 2026-07-28, Python SDK mcp 2.4.0, Messages API MCP connector beta `mcp-client-2026-11-21`, all as of December 2026.

**Starter pack:** `week18-shipfast-mcp-v2.zip` (sent in our chat). It is Week 17's solution plus the new modules. The starter shows **34 failed, 22 passed**. Push the result to the same `shipfast-mcp` repo and tag it `v0.2.0`.

---

## Lesson 1 — Your server is an OAuth resource server

In MCP's authorization model there are three parties:

- the **authorization server**: the customer's identity provider (Entra ID, Okta, Auth0, Keycloak). It signs people in and issues access tokens.
- the **client**: Claude Desktop, an IDE, the Claude API. It gets a token for the user and sends it on every request as `Authorization: Bearer ...`.
- the **resource server**: your MCP server. It checks the token and decides what the caller may do.

You never handle passwords, and you never run the sign-in. Your job is the checks.

### Discovery: how a client finds out where to sign in

A client that calls your server with no token gets a 401 that tells it where to look. I checked the solution's answer:

```
HTTP/1.1 401 Unauthorized
WWW-Authenticate: Bearer resource_metadata="http://127.0.0.1:PORT/.well-known/oauth-protected-resource/mcp"
```

That URL serves the **protected resource metadata** (RFC 9728). In the solution it holds `resource` (your canonical URL), `authorization_servers` (the IdP's issuer), `scopes_supported` and `bearer_methods_supported`. The client reads the IdP from it, signs the user in there, and comes back with a token. The specification makes this metadata a MUST for MCP servers. In the SDK you get it by passing `AuthSettings(issuer_url=..., resource_server_url=..., ...)` and a `token_verifier`.

### The checks on every token

The IdP signs JWTs with a private key and publishes the public keys as a JWKS. You verify locally, with no call to the IdP per request (you did this for Brightline in Week 10). For an MCP server, each check has a reason:

| Check | Stops |
| --- | --- |
| algorithm is RS256, from your list, not the token's | `alg: none` tokens, and HS256 tokens "signed" with your public key |
| signature, with the key named by `kid` | forged tokens |
| `iss` is your IdP | tokens from another IdP |
| `aud` is **your server's canonical URL** | tokens issued for some other API being replayed at you |
| `exp`, with a small leeway | stolen tokens living forever |

The audience check is the one teams skip. The specification says MCP servers MUST check that a token was issued for them (RFC 8707), and MUST NOT accept or pass on any other token. Without it, a token a user gave to some other app, which that app's operator can read, works on your server too.

The SDK has its own version of this check. I checked: building the server without setting `validate_token_resource` printed a deprecation warning that tokens are not checked against `resource_server_url`, and that the default becomes `True` in SDK 3.0. The solution sets it to `True` and *also* checks `aud` in the verifier. Two checks cost nothing here.

Two details from the field. Entra ID puts delegated scopes in `scp`, not `scope`, so `scopes_of()` reads both. And keys rotate: when a token arrives with a `kid` you have not seen, refetch the JWKS once, but at most once a minute, or anyone can make your server hammer the IdP by sending made-up `kid`s.

### Exercise 1.1 — Follow the trail by hand

Start the server with dev tokens (README, "Run it locally"). With `curl` only: get the 401, fetch the metadata URL from the challenge, and write down the authorization server and the scopes. Then send a request with `$TOKEN_MIA` and one with a token you edit by hand (change one character in the middle). Record both status codes.

### Exercise 1.2 — TODO 1 and TODO 2

Implement `_key_for` and `verify_token` in `auth.py`. Tests: `test_auth.py`. The rotation test moves a fake clock, so it runs instantly.

- Hint

  Read the header with `jwt.get_unverified_header` only to choose the algorithm check and the key; never trust anything else from it before the signature is checked. Pass `algorithms=ALLOWED_ALGORITHMS`, `audience`, `issuer` and `options={"require": [...]}` to `jwt.decode`. Return `None` for every failure: the SDK turns `None` into the 401.
- Solution

  See `solutions/src/shipfast_mcp/auth.py`. The cache rule in three lines:

  ```python
  stale = self._loaded_at is None or now - self._loaded_at >= self.min_refresh_seconds
  if kid not in self._keys and stale:
      self._keys, self._loaded_at = self.load_keys(), now
  ```

---

## Lesson 2 — Who can see what

A valid token says who the caller is. Your code decides what they can see. ShipFast has two kinds of users:

- ShipFast staff, in the IdP group `ShipFast-Ops`: every customer.
- A customer's own staff, whose token carries `shipfast_customer: CRM-xxxxx` (a custom claim the IdP adds): that one customer.

And two scopes: `shipfast.read` for everything read-only, and `shipfast.write` for actions.

`access.py` turns a token into a `Caller`. `current_caller()` reads the token of the request being handled with the SDK's `get_access_token()`. Over stdio there is no token, and the caller is the local operator: the specification says stdio servers take credentials from their environment, not from OAuth.

### Where each check happens

- **Server-wide scope** (`shipfast.read`): the SDK checks it before your code runs, because it is in `AuthSettings.required_scopes`. I checked: a token without it got `403` with `error="insufficient_scope"` in the challenge. One detail: the challenge's `scope=` listed every scope in `scopes_supported`, not only the missing one.
- **Per-tool scope** (`shipfast.write` for `hold_shipment`): the SDK has no per-tool scopes, so `Caller.require()` raises a `ToolError`. The specification suggests a 403 with the needed scope, so the client can ask the user to sign in again with more permissions. A tool error does not trigger that. It is a known gap: write it down in your README.
- **Row-level access** (which customers): in every tool, through `visible_shipment` and `visible_customer`.

One helper, `guarded()`, does the per-call part for every tool: find the caller, check the scope, take a rate-limit token, audit the call. A tool that forgets it is a hole, so the tests call every tool as a customer user.

### Hidden must look exactly like missing

You met this with policies last week. With customers it matters more: if `get_shipment` says "not yours" for another customer's shipment and "no shipment" for a made-up id, Mia at Waco Medical can work out which ids exist and how busy ShipFast's other customers are. `test_hidden_looks_exactly_like_missing` compares the two messages with the ids masked.

### Exercise 2.1 — TODO 3 and TODO 6

Implement `caller_from_claims` (ops group: all customers; the customer claim: that customer; anything else: nothing) and `visible_shipment`. Then run the HTTP tests.

- Hint

  "Anything else: nothing" means an empty `frozenset()`, not `None`: `None` means *all* customers. Mixing those two up is the classic bug here, and it fails open.

### Exercise 2.2 — Find the hole

`tickets_for(shipment_id=...)` filters tickets by `caller.can_see(t.customer_key)` even after it checked the shipment is visible. Explain a data shape where removing that second filter would leak a ticket to Mia. Then check whether this week's data has such a case.

- Solution

  A ticket filed by one customer about another customer's shipment (a consignee complaining about a shipper's delivery, say) carries the shipment id of a shipment Mia can see, but belongs to a customer she cannot. I checked this export: none of its 47 tickets points at another customer’s shipment. A real ticket system will have them sooner or later, so the filter stays: access checks belong on the rows you return, not only on the key you looked up.

---

## Lesson 3 — An action, and asking the user first

`hold_shipment` stops a shipment at the next depot. It is annotated `destructiveHint: true`, and it asks the user to confirm. In 2026-07-28 a server cannot send a request to the client in the middle of a call, so confirmation works as a **multi round-trip request**. Here is the real exchange, captured from the solution over HTTP (shortened):

```
-> POST /mcp   Mcp-Method: tools/call   Mcp-Name: hold_shipment
   {"method":"tools/call","params":{"name":"hold_shipment","arguments":{...},
    "_meta":{... "clientCapabilities":{"elicitation":{"form":{},"url":{}}}}}}
<- {"result":{"inputRequests":{"...confirm_hold":{"method":"elicitation/create",
     "params":{"message":"Put SH-0007147 on hold? Caddo Ceramics LLC, El Paso to Fort Worth, ...",
               "mode":"form","requestedSchema":{..."confirm":{"type":"boolean"}...}}}},
    "requestState":"v1.vA28PrBl..."}}
-> POST /mcp   (the same call again, plus)
   "inputResponses":{"...confirm_hold":{"action":"accept","content":{"confirm":true}}},
   "requestState":"v1.vA28PrBl..."
<- {"result":{"structuredContent":{"held":true,"shipment_id":"SH-0007147", ...}}}
```

The server answers the first call with a question instead of a result. The client shows it to the user, then sends the whole call again with the answer and the `requestState` blob it was given. In the SDK you write this as a parameter the model never sees:

```python
def hold_shipment(shipment_id: str, reason: str,
                  answer: Annotated[ElicitationResult[HoldConfirmation], Resolve(confirm_hold)]):
```

`confirm_hold` (the resolver) runs first and returns `Elicit(message, HoldConfirmation)`. The body runs only when the answer has arrived. I checked that `answer` does not appear in the tool's input schema, so the model cannot fill it in itself.

### Authorize before you ask

My first version checked the `shipfast.write` scope in the tool body. A read-only user was asked "Put SH-0007147 on hold?", said yes, and was then told they were not allowed. The resolver runs before the body, so **every check that can refuse goes in the resolver**: scope, visibility, whether the shipment can be held, whether a reason was given. `test_nobody_is_asked_to_confirm_what_they_cannot_do` asserts that three refused callers were never asked anything.

### Re-check after the answer

The server keeps nothing between the two rounds. Minutes can pass while the user reads the question, and the retry can reach a different instance. I counted the audit entries for one confirmed hold: `hold_shipment:check` twice, then `hold_shipment` once. The resolver ran on both rounds. The body still re-reads the shipment before changing it, because it might have been delivered while the user was thinking.

### What a confirmation proves, and what it does not

The SDK protects the round trip well. I checked three attacks against the solution:

- an answer sent with the first call, before any question: ignored, and the question was asked again (the SDK logged "the question changed since it was asked")
- a `requestState` that was empty or edited: refused, `-32602 Invalid or expired requestState`
- a different user retrying with Dana's `requestState`: refused the same way. The state is bound to the user who was asked.

But the server cannot know that a *person* answered. A badly built or malicious client can answer "accept" by itself. Confirmation is a safety feature for honest clients, not access control. Access control is the token, the scope and the row checks. That is why `hold_shipment` needs `shipfast.write` as well as a confirmation, and why a client without elicitation cannot call it at all: I checked that it gets `-32021`, "Client did not declare the form elicitation capability required by resolver".

### Exercise 3.1 — TODO 7 and TODO 8

Implement `confirm_hold` (all refusals first, then a message that names the shipment, customer, route, status, the effect and the reason) and the body of `hold_shipment` (declined: change nothing and mark the audit record `declined`; accepted: re-check, then hold).

- Hint

  Wrap the resolver's work in `guarded("hold_shipment:check", args, scope=WRITE)` so that refusals are audited too. A refused confirmation is exactly what a security review wants to see.

### Exercise 3.2 — Write the confirmation

The message is the only thing between a model's mistake and a stopped truck. Write two versions of it for a dispatcher at 6 a.m.: the one in the solution, and a shorter one. Which facts must stay? Then list two actions ShipFast might add later that should **not** be an MCP tool at all, even with confirmation, and say why.

- Solution (one answer)

  Keep: the shipment id, the customer, the route, the current status, what happens ("stops at the next depot"), and the reason the model gave. Without the reason, the user cannot spot a model that misread the request. Not tools at all: issuing refunds above a limit (money moves, and finance needs its own approval chain) and deleting customer records (irreversible, and a legal record). Offer a tool that *drafts* the request for a human to approve elsewhere.

---

## Lesson 4 — Audit, limits, and running more than one

### The audit log

Every call writes one JSON line: time, subject, client id, tool, arguments (free text cut to 200 characters), outcome (`ok`, `error` or `declined`), error detail and duration. Three rules:

- **Write it whatever happens.** The `finally` block is the point of TODO 4. The calls that fail are the ones an investigation needs.
- **Log who, not what they saw.** Arguments yes, results no: the audit log must not become a second, less protected copy of customer data.
- **Stderr in containers.** With no path set, the log goes to stderr, never stdout (over stdio, stdout is the protocol). ECS, App Runner and Kubernetes collect stderr for you.

### Rate limits

An agent in a loop can call `get_shipment` hundreds of times a minute. A token bucket per subject allows a burst, then a steady rate. The refusal is a tool error that says when to retry (“rate limit reached; retry in 0.5s”), so the model can wait instead of failing. Per person, not per server: one runaway client must not slow everyone else down. With several instances, each instance has its own buckets, so the real limit is the per-instance limit times the instance count. For a hard limit across instances, move the buckets to Redis (ElastiCache on AWS).

### Exercise 4.1 — TODO 4 and TODO 5

Tests: `test_limits_audit.py`, plus `test_rate_limit_per_person` and `test_every_call_is_audited_with_who` in `test_http.py`.

### The setting that breaks scaling

The 2026-07-28 protocol is stateless, so any instance can answer any request. Almost. Look again at the confirmation exchange: the `requestState` blob is encrypted by the server and decrypted when the answer comes back. The SDK’s default key is made when the process starts and held only by that process. Behind a load balancer, the first round can reach instance A and the answer can reach instance B, which cannot read A’s blob.

`test_scaling.py` starts two instances behind one URL and does exactly that. With the default, the answer was refused (`-32602 Invalid or expired requestState`; the server log said “unknown key”) and the shipment was not held. With a shared key (`SHIPFAST_STATE_KEYS`, passed to the SDK as `RequestStateSecurity(keys=[...])`), instance B finished the hold. The SDK documents key rotation without downtime as three rollouts: keys `[old, new]`, then `[new, old]`, then `[new]` once the state lifetime (10 minutes by default) has passed.

This failure would not show on your laptop, or in a demo with one instance. It shows the first week the customer scales to two tasks, as “confirmations randomly fail”. Knowing where state hides in a “stateless” system is FDE work.

### Exercise 4.2 — Explain it to an SRE

In five sentences, for ShipFast’s SRE who will run this: what `SHIPFAST_STATE_KEYS` is, why every instance needs the same value, where to store it (Secrets Manager, injected as an environment variable), how to rotate it, and what users see if it is wrong.

---

## Lesson 5 — Deploy it, and let Claude’s API call it

### On AWS

The server is a stateless container with a health check, so the usual pattern fits:

- **ECS Fargate** service with two or more tasks, behind an **Application Load Balancer**. HTTPS on the ALB with an ACM certificate; the ALB health check on `/healthz`.
- `SHIPFAST_STATE_KEYS` from **Secrets Manager**; the issuer, resource URL and JWKS URL as plain environment variables.
- Logs (and so the audit trail) to **CloudWatch Logs** through the task’s log driver. Set a retention period your customer’s security team agrees to.
- `SHIPFAST_RESOURCE_URL` must be the public URL clients use, e.g. `https://mcp.shipfast.example/mcp`, exactly as in tokens’ `aud`. Behind the ALB the container sees plain HTTP on port 8000; the audience check uses the configured URL, not the request’s, so it still works.

App Runner is a simpler alternative for a demo. For the IdP, any OIDC provider works: Cognito, Entra ID (the most common one in enterprise customers), Okta or Auth0. Register an API with the scopes `shipfast.read` and `shipfast.write`, and add the group and customer claims to its access tokens.

I could not run Docker in my workspace, so the `Dockerfile` is untested: building and running it is part of this week.

### The Messages API MCP connector

Last week you were the host and ran the tool loop yourself. Once the server has a public HTTPS URL, the Claude API can call it directly:

```python
client.beta.messages.create(
    model=..., max_tokens=2000, messages=[...],
    mcp_servers=[{"type": "url", "url": "https://mcp.shipfast.example/mcp",
                  "name": "shipfast", "authorization_token": user_token}],
    tools=[{"type": "mcp_toolset", "mcp_server_name": "shipfast",
            "default_config": {"enabled": False},
            "configs": {"get_shipment": {"enabled": True}, ...}}],
    betas=["mcp-client-2026-11-21"])
```

The reply contains `mcp_tool_use` and `mcp_tool_result` blocks: the API ran the loop. From the connector documentation: the URL must start with `https://`, only tools are supported (no resources or prompts), every server needs exactly one toolset, and `configs` is keyed by tool name. The connector cannot ask your user to confirm anything, so `connector_request` turns `hold_shipment` off.

It does that with an **allowlist** (everything off by default, read tools on), not a denylist (`hold_shipment` off). When someone adds `release_shipment` to the server next quarter, an allowlist keeps it off until a person decides otherwise.

`test_connector.py` checks the request against a fake API: the SDK sent the beta as the `anthropic-beta` header and parsed the `mcp_tool_use` and `mcp_tool_result` blocks. Calling a real deployed server is your job this week.

### Exercise 5.1 — TODO 9, then the real thing

Implement `connector_request`. Then deploy (stage 7 of the build) and ask three questions through `python -m shipfast_mcp.connector` with Mia’s token and with Dana’s. Check the audit log: the subject should be the person whose token you passed, even though the API made the calls.

---

## Build — shipfast-mcp v0.2, in stages

| Stage | You do | Done when |
| --- | --- | --- |
| 1 | Unzip over your Week 17 repo on a new branch, `uv sync`, run the tests | 34 failed, 22 passed |
| 2 | TODO 1–2: token verification | `test_auth.py` passes |
| 3 | TODO 3, 6: callers and visibility | the access tests in `test_http.py` pass |
| 4 | TODO 7–8: hold with confirmation | all hold tests pass; you can draw the two-round exchange from memory |
| 5 | TODO 4–5: audit and limits | `test_limits_audit.py` passes; read one real audit line aloud |
| 6 | Run locally with dev tokens; repeat Exercise 1.1; try a hold from the MCP Inspector (it supports the 2026-07-28 flow) | screenshots in `docs/` |
| 7 | Build the image; deploy to ECS Fargate (or App Runner) behind HTTPS with a real IdP; two tasks; shared state keys | a confirmed hold works from the Inspector against the deployed URL, several times in a row |
| 8 | TODO 9; call the deployed server through the API connector | answers and audit lines in `docs/week18.md` |
| 9 | Merge, tag `v0.2.0`, write `SECURITY.md` (below) | 56 passed, ruff clean, CI green |

Tear the AWS stack down when you are done, or keep it at one task and scale to two only for demos.

---

## Role-play — the security review

Message me **“Start Week 18 role-play”**. I play Priya Raman, ShipFast’s head of information security. Teresa from last week wants your server live for her team and for three pilot customers. Priya has 30 minutes and a checklist.

Your goals:

- walk her through how a request is authenticated and authorized, without hand-waving
- show how a customer user is kept to their own data, and how you know (tests, not promises)
- explain what the hold confirmation does and does not protect against
- agree what gets logged, for how long, and who can read the logs
- leave with a list of conditions for go-live, not a vague “looks fine”

She will ask at least one question you cannot fully answer. Say so, and say how you will find out.

---

## Decomposition case — the “pass the token through” design

A ShipFast developer proposes a quicker route for a new tool, `carrier_eta`: the MCP server takes the user’s access token and sends it on to Lone Star Freight’s API, “since they use the same IdP anyway”. The same proposal suggests one shared `shipfast.admin` scope for all ops staff, “to keep the IdP config simple”.

Write a one-page response:

1. Why does the MCP specification forbid passing the client’s token through to another service? Describe the attack in concrete terms for ShipFast and Lone Star.
2. What should the server do instead to call Lone Star? Give two options and when each fits.
3. What does a single admin scope cost ShipFast, compared with read and write scopes? Name one incident it would make worse.
4. Which of your Week 18 tests would you add or change to keep both mistakes from coming back?

Message me **“Review my Week 18 case”** with your answer.

---

## Writing task — SECURITY.md

Write `SECURITY.md` for the repo, for a customer’s security reviewer: the trust model (who signs tokens, what the server checks), the scopes and what each allows, how customer data is separated, what the hold confirmation is and is not, what is logged and where, rate limits, the known gaps (per-tool scopes are tool errors, not 403s; per-instance rate limits), and how to report a problem. At most two pages, no marketing.

---

## Done when

- [ ] All 56 tests pass, ruff is clean, CI is green, `v0.2.0` is tagged
- [ ] The server ran on AWS with two instances, a real IdP and shared state keys, and a confirmed hold worked repeatedly through the load balancer
- [ ] You called it through the Messages API connector with two different users, and the audit log shows the right subject for each
- [ ] You can explain, without notes, each token check and the attack it stops
- [ ] You can explain why `requestState` needs a shared key, and how to rotate it
- [ ] `SECURITY.md` written; role-play done; case reviewed
- [ ] The AWS stack is torn down or scaled to one task

**Next week:** Phase 3 moves from tools to agents. You build an agent that plans, uses your MCP server and kb together, keeps state across steps, and knows when to stop and ask a person.
