# Week 10: Integration and data modelling

**Phase 2, week 4 of 5.** Most FDE work is plumbing between systems the customer already owns. This week you connect four kinds of source the way you will on real sites: pushed events (webhooks), a database’s change stream (CDC), the customer’s identity provider (SSO), and two systems that disagree about who a customer is (entity resolution). Then you put an **ontology** on top: the objects, links and actions that operators and, later, AI agents actually work with.

| Block | Hours | What |
| --- | --- | --- |
| Learn | 8 | Five lessons: webhooks, CDC, SSO, entity resolution at scale, ontology design |
| Build | 9 | `brightline`: eight TODOs in seven stages, then an end-to-end demo |
| Customer drill | 3 | SSO onboarding call role-play, plus a decomposition case |
| Write | 2 | An integration design note for the customer’s IT team |

**The customer:** Brightline Facilities maintains HVAC, elevator and fire-safety equipment for businesses across Dallas, Fort Worth and Plano. The CRM pushes customer changes as webhooks; work orders live in a Postgres database you may only read through its change stream; billing is a separate system with its own customer list; staff sign in through the company’s identity provider. Dispatchers want one screen: open work orders, the right technician, one click to assign, and an audit trail.

**Starter pack:** `week10-brightline.zip` (sent in the chat alongside this tab).

```bash
unzip week10-brightline.zip && cd brightline
uv sync
uv run pytest -q          # starter: 67 failed, 17 passed
```

Same commands on Mac and in WSL. No Docker, database or internet needed: the identity provider in `tests/idp.py` is a fake, but it signs real RS256 tokens with a real key pair.

## Lesson 1: Webhooks you can trust (1.5 hours)

**The point:** a webhook is a vendor calling *your* URL when something happens. Four things go wrong, and you need a defence for each:

| Problem | Defence |
| --- | --- |
| Anyone on the internet can POST to your URL | Verify an HMAC signature made with a shared secret |
| An attacker records a genuine delivery and replays it next week | Reject timestamps older than a few minutes |
| The vendor delivers **at least once**: retries mean duplicates | Store the event id; a second delivery changes nothing |
| Your handler is slow, the vendor times out and retries, and the pile-up grows | Acknowledge fast: store the event, return 200, process later |

Brightline’s CRM signs deliveries the way Stripe does. The header carries a timestamp and one or more signatures:

```
Brightline-Signature: t=1767225600,v1=5257a869e7ec...
```

`v1` is `HMAC-SHA256(secret, f"{t}." + raw_body)`. Signing the timestamp *with* the body is what makes replay protection work: an attacker can’t change `t` without breaking the signature.

```python
signed = f"{timestamp}.".encode() + body
for secret in secrets:                      # more than one during a rotation
    expected = hmac.new(secret, signed, hashlib.sha256).hexdigest()
    if any(hmac.compare_digest(expected, c) for c in signatures):
        return timestamp
raise SignatureError("no matching signature")
```

Three details catch people out:

- **Verify the raw bytes.** If you parse the JSON and dump it again, spacing and key order can change and the signature no longer matches. In FastAPI that means `await request.body()`, not a Pydantic body parameter.
- **Compare in constant time.** `==` stops at the first differing character, so response times leak how much of a guess was right. `hmac.compare_digest` always takes the same time.
- **Rotate without downtime.** Add the new secret to the receiver, switch the vendor over, and remove the old secret a few days later. During the overlap the receiver accepts either, which is why `verify` takes a list.

**The inbox pattern.** The endpoint does only three things: verify, `INSERT OR IGNORE` into an inbox table keyed by event id, and return 200. A separate worker (`process_pending`) runs the business logic, counts attempts, and parks an event as `failed` after five tries so one poisoned event can’t block the queue. You’ll meet the same idea, called the *transactional outbox*, on the sending side.

### Exercise 1.1: break the comparison

In `verify`, replace the `compare_digest` line with `if expected in signatures:`. Predict which tests fail, then run `uv run pytest -q tests/test_webhooks.py`.

- Solution

  None: all 15 webhook tests still pass (I checked). The code is now open to a timing attack, but unit tests check *what* a function returns, not *how long* it takes. Some properties can only be protected by knowing why the code is written that way, and by code review. Put that line back.

### Exercise 1.2: forget the rotation

Change the loop to `for secret in secrets[:1]:` so only the newest secret is tried. Which test fails, and what would the customer see in production?

- Solution

  `test_rotation_accepts_either_secret` fails. In production, every delivery still signed with the old secret is rejected with a 401 during the rotation window. The CRM retries them, gives up after its retry limit, and those customer updates are simply lost. Nobody notices until a dispatcher sends a technician to an old address.

### Exercise 1.3: why not process inline?

Give two reasons to store-then-process rather than run the handler inside the HTTP request, and one cost of doing it.

- Solution

  Reasons: the vendor gets a fast 200, so it doesn’t time out and send duplicates; a bug or outage downstream doesn’t lose events, because they wait in the inbox until you fix it and reprocess. The cost: processing is now *eventually* consistent. The dashboard may lag the CRM by seconds, and you need monitoring on the inbox (pending count, oldest pending, failed count).

## Lesson 2: Change data capture (1.5 hours)

**The point:** when a customer’s system of record is a database you may not modify, you still need every change to it, quickly, without hammering it.

The tempting approach is to poll: `SELECT * FROM work_orders WHERE updated_at > :last_run`. It has three problems: deleted rows never show up, rows changed twice between polls show only their last state, and anyone who forgets to set `updated_at` makes changes invisible. **Log-based CDC** reads the database’s own write-ahead log instead. Postgres exposes it through logical replication; **Debezium** is the common open-source tool that turns it into a stream of events, usually on Kafka.

Each event carries an operation, the row before and after, and its position in the log:

```json
{"op": "u", "lsn": 1042,
 "before": {"id": "WO-00017", "status": "open"},
 "after":  {"id": "WO-00017", "status": "assigned"}}
```

`op` is `c`, `u` or `d` (create, update, delete), or `r` for rows read during the **initial snapshot**. A new consumer first gets every existing row as an `r` event, then the live changes. The `lsn` (log sequence number) only ever grows, so a larger lsn means a later change.

The stream is at-least-once and only ordered within a partition. In practice you will see duplicates, and sometimes an old event after a newer one. The replica’s rule copes with both:

> For each key, keep the change with the highest lsn. Ignore anything not newer than what you hold. A delete is stored as a **tombstone** (the lsn, no row), not removed.

Without the tombstone, a late update for a deleted row looks new and brings the row back to life.

### Exercise 2.1: delete for real

In `Replica.apply`, make a delete *remove* the key instead of storing `(lsn, None)`. Predict the damage, then run `uv run pytest -q tests/test_cdc.py`.

- Solution

  23 of 29 tests fail (I checked): the resurrection test, 21 of the 25 shuffled-delivery runs, and `test_duplicates_change_nothing`. That last one surprises people. Replaying the history re-delivers WO-2’s snapshot row (`r`, lsn 100). With no tombstone to compare against, it looks new, so a deleted work order reappears as open.

### Exercise 2.2: where to resume

`Replica.checkpoint` is the highest lsn applied. After a crash, is “resume from `checkpoint`” safe when events can arrive out of order?

- Solution

  No. If lsn 105 was applied but 103 was still in flight when you crashed, resuming after 105 skips 103 forever. Real consumers commit their **position in the stream** (a Kafka offset per partition) only after everything before it is safely applied, and rely on the lsn rule above to make re-reading harmless. “Max lsn seen” is good for monitoring lag, not for resuming.

## Lesson 3: SSO with OIDC, and enough SAML (2 hours)

**The point:** enterprise customers will not let you run your own passwords. Their staff sign in with the company’s identity provider (IdP): Microsoft Entra ID, Okta, Ping or Keycloak. Your app trusts the IdP’s signed statement about who the user is.

### The OIDC flow, in one paragraph

The browser is sent to the IdP with your client id, a redirect URI, a random `state` and a `nonce`, plus a PKCE code challenge. The user signs in there (with MFA, under the customer’s policies, which is the whole point). The IdP redirects back with a one-time **code**. Your backend swaps the code for tokens over a direct HTTPS call. You get an **ID token** (a JWT saying who signed in, for your app) and usually an **access token** (for calling APIs, with `aud` set to the API). APIs, like brightline’s, receive access tokens as `Authorization: Bearer ...`.

### Verifying a token

The IdP publishes its metadata at `{issuer}/.well-known/openid-configuration`, which points to a **JWKS**: its public signing keys, each with a `kid`. You fetch and cache those keys, then verify every token locally:

1. **Pin the algorithm.** Accept `RS256` only. Never let the token’s header choose: forged tokens with `alg: none` are a classic attack.
2. **Find the key by `kid`.** Unknown kid? The IdP may have rotated keys: refresh the JWKS once, then reject.
3. **Check the signature and the claims:** `iss` is the customer’s tenant, `aud` is *your* app or API, `exp` hasn’t passed (allow about 60 seconds of clock skew), and `sub` exists.
4. **ID tokens only:** `nonce` must equal the one you sent, which stops a stolen token being replayed into a new sign-in.

Then map the IdP’s **groups** to your app’s roles (`BL-Dispatch` to `dispatcher`), and grant nothing for groups you don’t recognise. Agree the group names with the customer’s IT team on day one: they own them, not you. One Entra-specific trap: past a limit (200 groups in a JWT), Entra stops listing groups in the token and sends a pointer to Microsoft Graph instead. Users in many groups suddenly lose their roles unless you handle that case.

### SAML, briefly

SAML is the older standard: XML assertions signed by the IdP and posted through the browser. Many large customers still use it for older apps. The checks are the same in spirit: signature, issuer, audience, time window. But XML signatures have their own attack class (signature wrapping), so **never parse SAML by hand**. Use a maintained library such as `pysaml2` or `python3-saml`. If the customer offers both, choose OIDC.

### What to ask the customer’s IT team for

The issuer URL or metadata URL, a registered client id with your redirect URIs (one per environment), the groups to put in tokens and their exact names, the token lifetime, and two test users: one with a role and one without. This list is the core of this week’s writing task.

### Exercise 3.1: drop the algorithm check

Delete the two lines in `verify_token` that reject algorithms outside `ALLOWED_ALGORITHMS`. Is brightline now open to `alg: none` tokens? Run `tests/test_oidc.py` and read the failure carefully.

- Solution

  One test fails, `test_unsigned_tokens_are_rejected`, but only because the error message changed. The forged token is **still rejected**: PyJWT’s `algorithms=["RS256"]` refuses it with `InvalidAlgorithmError`. That’s defence in depth: two independent checks, so removing one doesn’t open the door. Keep both: libraries change their defaults, and your own check gives a clear error message.

### Exercise 3.2: drop the audience

Put 3.1 back, then remove `audience=config.audience` from the `jwt.decode` call. What breaks, and why is PyJWT right?

- Solution

  Four tests fail (I checked), including `test_a_good_token_verifies`: PyJWT raises `InvalidAudienceError` for every token that carries an `aud` you didn’t ask about. It’s right to: without an audience check, a token the same IdP issued for some *other* app (the customer’s HR system, say) would be accepted by yours. That mistake is called a confused deputy.

## Lesson 4: Entity resolution at scale (1.5 hours)

**The point:** in Week 8 you deduplicated one messy file. Now two systems each have about 3,000 customers, and you must say which CRM customer is which billing account, quickly and with numbers you can defend. Comparing everything with everything is 9,000,000 pairs. That’s fine today, but impossible at 3 million, so you learn the scalable shape now:

**normalise, then block, then score, then decide, then evaluate.**

1. **Normalise** each field once: `"OAK PLUMBING, L.L.C."` becomes `oak plumbing`, `+1 (214) 555-0101` becomes `2145550101`, and `75201-1234` becomes `75201`.
2. **Block:** only compare records that share a cheap key. One key always misses something (firms move, phones go missing, names get typos), so use several keys and compare a pair if it shares **any** of them.
3. **Score** each candidate pair: here, half name similarity (`rapidfuzz` token sort ratio), a quarter same ZIP, a quarter same phone.
4. **Decide:** best score first, each record used at most once (**one-to-one**), above a match threshold. Just below the threshold is a **review band** for a person to check.
5. **Evaluate** against a labelled set: precision (how many matches are right) and recall (how many true pairs you found). Real projects have no labels, so you make some: hand-check 200 random pairs with the customer.

The numbers from `tools/er_report.py` and my experiments on the sample data:

| Blocking on | Candidate pairs | True pairs kept |
| --- | --- | --- |
| ZIP only | 24,967 | 96.6% |
| Phone only | 2,328 | 91.3% |
| Name prefix only | 64,225 | 90.4% |
| Any of the three | 86,796 (under 1% of all pairs) | 100% |

| Match threshold | Precision | Recall | In review band |
| --- | --- | --- | --- |
| 0.5 | 0.921 | 0.998 | 0 |
| 0.6 | 0.995 | 0.996 | 0 |
| **0.7 (chosen)** | **0.999** | **0.996** | 12 |
| 0.8 | 1.000 | 0.882 | 317 |

For contrast, joining on exact normalised name gives **17% precision and 19% recall**: many different firms share names like “Oak Plumbing”, so the first one with that name is usually the wrong one. Dropping the one-to-one rule at 0.7 lowers precision to 0.980.

At real scale, look at **Splink**: an open-source library for probabilistic record linkage (the Fellegi-Sunter model) that runs on DuckDB or Spark and learns field weights instead of you guessing them.

### Exercise 4.1: why does 0.8 collapse?

Recall falls from 99.6% to 88.2% between thresholds 0.7 and 0.8. Using the scoring weights, explain exactly which true pairs fall out.

- Solution

  A true pair whose billing record has no phone (about 6% of them), or a different phone, or a ZIP from after the firm moved, can score at most 0.5 × 1.0 (perfect name) + 0.25 (one field matches) = **0.75**. At a threshold of 0.8 every such pair is lost, however good the name match. A threshold is a business decision about which mistakes cost more, so show the customer this table and let them choose.

### Exercise 4.2: read the review queue

Run `tools/er_report.py` and look at the review pairs. What do you notice, and what would you recommend?

- Solution

  All 12 are *different* firms in the same ZIP whose names share a word: “lakeside catering” versus “riverside catering”. Token sort ratio rewards the shared word. You might recommend either of these, and the choice is the customer’s: (a) drop the review band for now, since it only produces false alarms on this data, or (b) keep it and add a rule that both distinctive words must match. Either way, the evidence is the 12 rows you looked at.

## Lesson 5: Designing an ontology (1.5 hours)

**The point:** a dispatcher doesn’t think in tables. They think “this **work order** is for that **elevator** at the **Plano site** of **Lakeside Dental**; **assign** a technician who can fix elevators and works in Plano”. An ontology models exactly that, and it’s the core idea behind Palantir Foundry, where FDEs spend much of their time:

- **Object types:** the nouns, each with properties and one canonical id. Brightline has Customer, Site, Asset, Technician and WorkOrder.
- **Link types:** how objects relate. A Customer has Sites, a Site has Assets, and an Asset has WorkOrders.
- **Action types:** the verbs, with rules. You can assign a technician only if the order is open, the technician has the asset’s skill, and they work in the site’s region.

In `ontology.py`, objects are frozen Pydantic models. Two paths change them, and only two:

| Path | Who | Rules? | Audited? |
| --- | --- | --- | --- |
| `sync(obj)` | Source systems: the CRM webhook handler, the CDC replica | No: the source is the truth for its own fields | Via the source system |
| `apply(action, actor)` | People in the app, and later AI agents | Yes: `check()` runs first and refuses with nothing changed | Yes: who, what, when, parameters |

This split matters a great deal in Phase 3. When an agent can only change the world through actions, every rule and every audit entry applies to it automatically. The ontology is what makes letting an LLM act on a customer’s operations defensible.

**How to design one on a customer site:**

1. Start from **decisions and verbs**. Ask “what do you do all day, and what do you need to see to do it?”, not “what tables do you have?”.
2. Name things in **their** words (“work order”, not `wo_hdr`).
3. One canonical id per object; keep every source system’s id as a property. Entity resolution is how a Customer gets both its CRM id and its billing account.
4. Put each rule in exactly one action, not in five screens.
5. Start with the three to five objects that one workflow needs. Grow from there, never from a data model of the whole company.

### Exercise 5.1: add an action

Write `ReassignTechnician(work_order_id, technician_id, reason)`: the order must be **assigned**, the new technician must pass the same skill and region checks, the reason must not be empty, and the new technician must differ from the current one. Add three tests.

- Hint

  Move the skill and region check from `AssignTechnician.check` into a small function, `_tech_fits(ontology, order, tech)`, and call it from both actions. Duplicated rules drift apart.

### Exercise 5.2: where does entity resolution live?

Your Lesson 4 matches link CRM customers to billing accounts. Sketch how they enter the ontology, and what happens to the review queue.

- Solution

  Add `billing_account_id: str | None` to Customer and set it through `sync()`, because the matcher is a pipeline, not a person. Turn the review queue into objects (a `MatchCandidate` with both ids and the score) and give it two actions, `ConfirmMatch` and `RejectMatch`. Then a human decision is audited, and the pipeline must respect it next time it runs: a rejected pair must never be auto-matched again.

## Build: brightline in seven stages (9 hours)

| Stage | You write | Tests | Time |
| --- | --- | --- | --- |
| 1 | Read `app.py` first: it shows how all the pieces meet | None yet | 30 min |
| 2 | TODO 1 `verify`, TODO 2 `Inbox.accept` | `tests/test_webhooks.py` | 1.5 hr |
| 3 | TODO 3 `Replica.apply` | `tests/test_cdc.py` | 1 hr |
| 4 | TODO 4 `verify_token` | `tests/test_oidc.py` | 1.5 hr |
| 5 | TODO 5 `blocking_keys`, TODO 6 `resolve` | `tests/test_er.py`, then `tools/er_report.py` | 2 hr |
| 6 | TODO 7 `AssignTechnician.check`, TODO 8 `CloseWorkOrder.check` | `tests/test_ontology.py`, `tests/test_app.py` | 1.5 hr |
| 7 | Run `tools/demo.py`; write the README; tag v0.1.0 | All 84 tests | 1 hr |

Commit each stage on its own branch, as in earlier weeks. Each TODO comment states the rule to implement; `solutions/` holds a finished copy of each file.

**Stage 2 tip.** `INSERT OR IGNORE` plus `cursor.rowcount` tells you in one statement whether the row was new. Don’t SELECT first and INSERT second: two deliveries arriving together can both pass the SELECT.

**Stage 4 tip.** Read `tests/idp.py`. It’s about 40 lines, and once you’ve minted a token yourself, JWTs stop being magic. Paste one of its tokens into a JWT decoder you run locally (`uv run python -c "import jwt,sys; print(jwt.decode(sys.argv[1], options={'verify_signature': False}))" <token>`). Never paste a real customer token into a website.

**Stage 7: what the demo prints.** It shows a CRM delivery accepted, then the same delivery marked `duplicate`, the customer renamed in the ontology, `/me` showing the `dispatcher` role, an assignment refused with 409 because the technician has the wrong skill, a correct assignment, and a one-line audit log naming the signed-in user. Put that output in your README: it’s the whole week in 15 lines.

### Stretch goals

1. **Real IdP.** Run Keycloak in Docker, create a realm, a client and a `BL-Dispatch` group, and point brightline at it with `fetch_jwks`. Get a token with the client-credentials flow and call `/me`.
2. **JWKS refresh.** Cache the keys with a TTL. On an unknown `kid`, refetch once (at most once a minute), then fail. Test it with two `FakeIdP` keys and a rotation.
3. **Outbox.** When `apply()` succeeds, also write an event (`work_order.assigned`) to an outbox table, and send it as a *signed* webhook to a mock technician-app endpoint. Now you are the sender, so reuse `sign`.

## Customer drill and writing task (5 hours)

### Role-play: “SSO onboarding call” (45 minutes)

**Setup:** Marcus runs identity at Brightline (Entra ID). He’s busy and wary: the last vendor asked for a global admin account. You need SSO working by Friday.

**Your goals:**

1. Ask for exactly what you need (Lesson 3’s list) and explain why you need nothing more: no admin rights, and no user passwords ever.
2. Agree the group names and who decides who’s in them (him, not you).
3. Handle his question: “What happens when someone leaves the company?” (Answer: he disables them in Entra, new sign-ins fail at once, and existing tokens expire within their lifetime, so agree a short one.)

**To start:** message me “Start Week 10 role-play”.

### Decomposition case: “Connect our three systems so dispatch has one screen” (45 minutes, timed)

A facilities company has a CRM with webhooks, a work-order database they won’t let you write to, and a billing system that exports a CSV each night. Write out: what you’d connect first and why, the ontology’s first three to five object types, how each source enters it, where entity resolution fits, the first action you’d build, and what you’d show the customer at the end of week one.

Then message me “Review my Week 10 case”.

### Writing: an integration design note (2 hours)

Write `docs/integration.md` for Brightline’s IT team, at most two pages. For each source (CRM webhooks, work-order CDC, billing CSV, Entra SSO), say what data flows in which direction, what you need from them (URLs, secrets, ports, accounts), how it’s secured, and what happens when it fails. End with a table of open questions, each with an owner and a date. Customers’ IT teams read documents like this with a security reviewer beside them, so be precise and boring.

## Done when

- [ ] Exercises 1.1 to 5.2 attempted, each before opening its solution
- [ ] All 84 tests pass, and `ruff check` is clean
- [ ] `tools/er_report.py` shows precision of at least 0.99 and recall of at least 0.98, and you can explain the threshold choice
- [ ] `tools/demo.py` output is in your README
- [ ] `ReassignTechnician` (Exercise 5.1) is written and tested
- [ ] The integration design note is written
- [ ] Role-play and decomposition case done

**Next week:** Week 11 builds operator apps with Streamlit, then the Phase 2 project, **P2: Customer 360**: pipeline, entity resolution, ontology and an app, deployed end to end.
