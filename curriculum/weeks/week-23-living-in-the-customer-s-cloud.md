# Week 23 — Living in the customer’s cloud

**Phase 4 · Week 23 of 30 · about 14 hours**

Last week P3 learned to install with no internet. This week it moves into someone else’s AWS account. You set up a second account that plays the customer. In it, P3 runs in a VPC with no route to the internet, reaches Claude through Amazon Bedrock over a private endpoint, and is operated by you through a role the customer created and can revoke. That is how many enterprise AI deployments look, and FDE system-design interviews probe every piece of it.

You know Terraform, IAM and VPCs from your day job, so this week treats the infrastructure as review and concentrates on what is specific to AI workloads and to working inside someone else’s account.

**By the end of the week you can:**

- set up cross-account access the way security teams expect: one role, an ExternalId, a source identity, a permissions boundary
- keep a long-running worker’s assumed-role credentials fresh, and its Claude client in step with them
- call Claude through Bedrock from a private subnet, over PrivateLink, and prove that the traffic stays private
- write IAM and network promises as tests that run on every push
- explain the same design on Azure and Google Cloud

**Starter pack:** `week23-custcloud.zip` (sent in our chat). The starter shows **13 failed, 11 passed**. No AWS account is needed for the tests; you need two for the build (stage 6 onward).

---

## Lesson 1 — Working inside someone else’s account

The customer gives you a role in *their* account; you never get long-lived keys for it. The role’s trust policy (`policies/trust-vendor.json`) says who may assume it, and on what conditions:

- **One principal:** your account’s `p3-deployer` role, not your whole account.
- **ExternalId:** a value the customer chose and gave you out of band. It prevents the *confused deputy* problem: without it, anyone who persuades your tooling to assume a role ARN could make it act in this customer’s account. With it, your tooling must also present this customer’s secret.
- **SourceIdentity:** who is acting (`mike@shipfast.example`). It is set when the role is assumed, cannot be changed in that session, and appears in the customer’s CloudTrail, so their auditors see a person, not just “the vendor”.
- **A permissions boundary** caps whatever is later attached to the role, and limits it to one region.

On your side, `terraform/vendor/main.tf` deploys into the customer account with a provider that assumes that role, passing `external_id` and `source_identity`.

### Credentials that expire

Assumed-role credentials last an hour by default. A worker that triages tickets all day must refresh them **before** they expire: a request made with credentials that expire mid-request fails. `AssumedRole.get()` reuses the credentials until they are within five minutes of expiry, then assumes the role again. `test_assume_once_then_refresh_before_expiry` checks the exact parameters sent to STS with botocore’s `Stubber`, and the refresh timing with a fake clock.

### Exercise 1.1 — TODO 1

Implement `AssumedRole.get()`. Include `SourceIdentity` only when one was given.

- Hint

  Compare `expires_at - clock()` with `refresh_margin`, not with zero. The Stubber fails the test if you send any parameter it did not expect, which is how it catches a missing `ExternalId`.

### Exercise 1.2 — TODO 6, and a review

Implement `lint_trust()`: any `Allow` statement whose AWS principal is outside the customer’s account must have an `sts:ExternalId` condition, and a `"*"` principal is always a problem. Then review `policies/trust-vendor.json` and the boundary in `iam.tf` as if you were the customer’s security team. Write down one thing you would still ask to change.

---

## Lesson 2 — Claude through Bedrock, privately

Inside the customer’s account, P3 calls Claude through **Amazon Bedrock**, billed to their AWS account and governed by their IAM. Anthropic’s SDK has a client for each of Bedrock’s two endpoints:

|  | `bedrock-mantle` | `bedrock-runtime` |
| --- | --- | --- |
| SDK client | `AnthropicBedrockMantle` | `AnthropicBedrock` |
| What it serves | the Claude Messages API at `/anthropic/v1/messages` | Bedrock’s `InvokeModel` |
| Model id | `anthropic.claude-sonnet-5-5` | an inference profile, such as `us.anthropic.claude-sonnet-5-5` |
| IAM action | `bedrock-mantle:CreateInference` | `bedrock:InvokeModel` |

I checked how each client signs and addresses a request by capturing requests before they left (`test_credentials_bedrock.py`). With the role’s temporary credentials, the mantle client posted to `https://bedrock-mantle.us-east-1.api.aws/anthropic/v1/messages`, signed with SigV4 for the service `bedrock-mantle` and with the session token in `x-amz-security-token`. The runtime client posted to `/model/us.anthropic.claude-haiku-5-5/invoke` on `bedrock-runtime`, with the model in the path rather than the body, signed for the service `bedrock`.

Anthropic’s documentation describes the mantle endpoint as accepting the same request body as the Claude API, and lists features that neither Bedrock endpoint offers (among them the Message Batches API and server-side tools such as web search). Check that list against what P3 uses before you promise a customer anything.

### PrivateLink and private DNS

Both endpoints can be reached through **interface VPC endpoints** (`com.amazonaws.<region>.bedrock-mantle` and `...bedrock-runtime`). AWS’s documentation says that with **private DNS** enabled on the endpoint, no code changes: the normal hostname resolves to the endpoint’s private addresses inside the VPC. Without private DNS, you must point the client at the endpoint’s own DNS name, and this is where I found a trap: the mantle client appends `/v1/messages` to its base URL, and its default base URL ends in `/anthropic`. Give it a bare endpoint hostname and requests go to `/v1/messages`, missing `/anthropic`. `vpce_base_url()` adds it back, and a test pins the right path.

### Clients and refreshed credentials

The SDK client keeps the keys it was built with. `ClaudeFactory.client()` asks the role for credentials on every call and builds a new client only when they change, so a worker that started at 9:00 is still signing with valid keys at 10:05.

### Exercise 2.1 — TODO 2 and TODO 3

Implement `bedrock_model()` and `ClaudeFactory.client()`. Then change P3’s llmdesk client to take its Anthropic client from a factory, so the same code runs against the Claude API on your laptop and against Bedrock in the customer account. Keep a test for each.

- Hint

  The frozen `Creds` dataclass compares by value, so `creds != self._for` tells you when the role refreshed. Pass `client_options` through to the constructor: the tests use it to inject a capturing `http_client`.

---

## Lesson 3 — A network with no way out

`terraform/customer/network.tf` builds the network that the architecture document promises:

- private subnets only: no internet gateway, no NAT gateway, no public IPs, and a route table with only the VPC’s local route
- interface endpoints, all with private DNS, for everything P3 needs: `bedrock-mantle`, `bedrock-runtime`, `sts`, `logs`, `ecr.api`, `ecr.dkr`, `secretsmanager`; and an S3 gateway endpoint for the data bucket
- an endpoint policy on the Bedrock endpoint allowing only the customer’s own principals and only the named models
- security groups allowing HTTPS to the endpoints and S3, and nothing else

### Promises as tests

A security review approves a design once; the code changes every week. `test_terraform.py` reads the Terraform as data (with `python-hcl2`) and checks the promises on every push: no internet gateway, NAT or extra routes; no security-group rule open to `0.0.0.0/0`; every interface endpoint P3 needs, with private DNS; the vendor role bounded and using the reviewed trust file; the vendor side passing an ExternalId and a source identity. `custcloud.policies` lints the policy files the Terraform loads, so `Resource: "*"` on a Bedrock invoke permission fails the build.

The tests parse the Terraform; they do not plan it. I could not run Terraform or reach AWS in my workspace, so `terraform validate`, `plan` and `apply` are yours. Two values are yours to fill in from AWS’s documentation: the resource ARN format for `bedrock-mantle:CreateInference` (variable `mantle_model_arns`; never `*`), and the model ids enabled in the customer’s region.

### Exercise 3.1 — Break a promise on purpose

Add a NAT gateway and a route to it in a branch, then a security-group rule to `0.0.0.0/0`. Watch the tests fail and read their messages: would a reviewer know what went wrong? Improve one message.

---

## Lesson 4 — Preflight: prove it from the inside

Terraform says what should exist. Preflight checks what actually happens, from inside the VPC, before go-live and after every change. Each check proves one promise:

| Check | Passes when |
| --- | --- |
| identity | `get_caller_identity` is the customer’s role (`assumed-role/ShipFastP3App/...`), in their account |
| private DNS | the Bedrock and STS hostnames resolve only to private addresses; a public address means traffic would leave the VPC |
| no egress | `pypi.org:443` and `api.anthropic.com:443` cannot be reached |
| Bedrock | a one-token call to Claude Haiku 5.5 succeeds through the endpoint |

The “no egress” check is the unusual one: it passes when connections *fail*. Most teams test that things work; a locked-down deployment must also test that things do not.

### Exercise 4.1 — TODO 4 and TODO 5

Implement `check_private_dns()` (no answer at all is also a failure) and `check_no_egress()`. Then run `preflight` for real from a task in the private subnet (stage 7) and save its output for the security review.

---

## Lesson 5 — The same design on Azure and Google Cloud

Customers on other clouds will ask whether P3 can run there. The pattern carries over; the names change:

|  | AWS | Microsoft Azure | Google Cloud |
| --- | --- | --- | --- |
| Claude in the customer’s cloud | Amazon Bedrock | Microsoft Foundry | Vertex AI |
| SDK client | `AnthropicBedrockMantle` / `AnthropicBedrock` | `AnthropicFoundry` | `AnthropicVertex` |
| Identity for the app | IAM role | managed identity (Entra ID) | service account |
| Vendor access | cross-account role with ExternalId | guest access or Lighthouse, scoped role assignment | IAM on the customer’s project, possibly with workload identity federation |
| Private connectivity | PrivateLink interface endpoints | Private Link / private endpoints | Private Service Connect |

The SDK classes are the ones in the Anthropic SDK version this course uses (I checked that all four exist in 2.23). What each cloud offers for Claude changes often, so check the current documentation before promising a feature.

### Exercise 5.1 — One page for an Azure customer

A prospect runs on Azure and uses Entra ID everywhere (familiar ground for you). Write one page mapping P3’s AWS design onto Azure: the identity for the app, how you get operator access, private connectivity, where the logs go, and what you would need to verify first.

---

## Build — in stages

| Stage | You do | Done when |
| --- | --- | --- |
| 1 | Unzip, `uv sync`, run the tests; read the Terraform and the policy files | 13 failed, 11 passed |
| 2 | TODO 1 and 6: credentials and trust linting | their tests pass |
| 3 | TODO 2 and 3: Bedrock ids and the client factory | their tests pass |
| 4 | TODO 4 and 5: preflight checks | all 24 tests pass |
| 5 | Make P3’s llmdesk client come from a factory: Claude API locally, Bedrock in the customer account | P3’s tests pass both ways (fake transport) |
| 6 | Create a second AWS account (an AWS Organizations member account is easiest). Enable the Claude models in Bedrock there. Apply `terraform/customer`, then `terraform/vendor` from your account | `deploying_as` shows your source identity in the customer account |
| 7 | Run P3 as an ECS Fargate task in the private subnets with the Week 22 image; run `preflight` from a task there | preflight passes; output saved in `docs/week23.md` |
| 8 | Run P3’s live evals on 20 tickets through Bedrock; compare cost and latency with the Claude API | a table in `docs/week23.md` |
| 9 | Check the customer’s CloudTrail for your deploy and P3’s calls | screenshots showing the source identity and the app role |
| 10 | Push, tag `v0.1.0`; tear down, or scale to zero | the stack costs nothing while idle |

Keep an eye on cost: interface endpoints are billed per hour per Availability Zone, so seven endpoints in two zones cost money even when P3 is idle. Destroy the stack between sessions.

---

## Role-play — the customer’s cloud team

Message me **“Start Week 23 role-play”**. I play Priya Raman again (ShipFast’s head of security from Week 18), now with Sam Ortiz from their cloud platform team. ShipFast’s leadership wants P3 inside ShipFast’s own AWS organisation, operated by you as an outside contractor. Sam owns the landing zone and has strong opinions about who gets which role.

Your goals:

- agree how you get access: which role, what it can do, how it is revoked, and how they see what you did
- explain why P3 needs no internet route, and what it needs instead
- agree who owns what after go-live: model access in Bedrock, the VPC, the endpoints, the costs, incident response
- leave with a written list of what Sam’s team creates and what you create

---

## Decomposition case — “just give us admin”

A vendor deploying an AI assistant into a bank’s AWS account asked for an IAM user with `AdministratorAccess` and long-lived access keys, “to save time during setup”. The bank agreed for a two-week pilot. Six months later the keys are still active, are stored in the vendor’s CI, and the pilot is in production with a NAT gateway “temporarily” added so the app could reach the vendor’s licence server.

Write a one-page remediation plan:

1. List every risk in this setup, most serious first.
2. Design the replacement access model (roles, ExternalId, source identity, boundaries, session length) and the order to switch over without an outage.
3. How do you remove the NAT gateway? What does the app need instead, and how do you prove nothing else depends on it?
4. Which tests and preflight checks would keep this from drifting back?

Message me **“Review my Week 23 case”** with your answer.

---

## Writing task — the architecture page

Write one page plus one diagram for the customer’s architecture review board: the accounts and who controls each; the network, with every path in and out (there should be only endpoints); identities and what each may do; where data lives and where it goes; where Claude runs and how requests reach it; what is logged and where; and how access is revoked. Number every claim, and point each one at the test or preflight check that proves it.

---

## Done when

- [ ] All 24 tests pass, ruff is clean, CI is green, `v0.1.0` tagged
- [ ] P3 ran in the customer account with no internet route, calling Claude through Bedrock over PrivateLink
- [ ] `preflight` passed from inside the VPC, and its output is saved
- [ ] P3 runs against the Claude API locally and Bedrock in the customer account with no code change, only configuration
- [ ] CloudTrail shows your source identity on every deploy
- [ ] You can explain, without notes, the confused-deputy problem and how the ExternalId prevents it
- [ ] Role-play done, case reviewed, architecture page written; the stack is torn down

**Next week:** security and compliance. You threat-model P3, answer a real-style security questionnaire, and handle PII, secrets and audit evidence the way SOC 2 and HIPAA reviewers expect.
