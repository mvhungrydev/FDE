# Forward Deployed Engineer curriculum (Python)

Dec 20, 2026 · @Mike

## Overview

This is a 30-week, Python-first programme of about 660 hours (22 hours a week) that takes you from scripting-level Python to interview-ready for Forward Deployed Engineer (FDE) roles at both AI labs and Palantir-style data companies. RAG, MCP and agents each get two weeks. It ends with a portfolio of four projects and a capstone engagement that mirror what FDEs ship.

### What the job is

An FDE embeds with a customer and writes production code against that customer’s real problem, after the sale and with no sales quota. One FDE who moved from Palantir to Rippling describes it as three hats at once: consultant, product manager and software engineer. There are two flavours:

- **Palantir-style (FDSE):** data integration, pipelines and an ontology over the customer’s messy systems.h
- **AI-lab style (OpenAI, Anthropic, Databricks, AI startups):** LLM apps, RAG, agents and evals deployed inside enterprise environments.

This curriculum teaches the shared core plus both specialisations.

### What employers ask for

A review of 14 FDE postings from August 2026 found these skills stated outright ([Interview Kickstart](https://interviewkickstart.com/blogs/articles/forward-deployed-engineer-skills-job-posting-analysis)):

| Skill | Share of postings | Taught in |
| --- | --- | --- |
| Stakeholder communication | 93% | Running threads, Phase 5 |
| Production coding | 86% | Phase 1 |
| LLM or agent development | 86% | Phase 3 |
| Customer discovery | 79% | Running threads, Phase 5 |
| Adoption ownership | 71% | Phase 5 capstone |
| APIs and integrations | 64% | Phases 1 and 2 |
| Cloud infrastructure | 57% | Phase 4 |
| Data systems | 50% | Phase 2 |
| Security | 50% | Phase 4 |
| Evaluations | 36% | Phase 3 |
| Observability | 29% | Phase 4 |

The same review notes employers want reliability, evals and monitoring in production, not demos, and portfolios that show the integration layer.

### How each week runs

| Block | Hours | What you do |
| --- | --- | --- |
| Learn | 8 | Read and work through staged exercises (TODOs, then hints, then solutions) |
| Build | 9 | The week’s deliverable, with tests, committed to GitHub |
| Customer drill | 3 | One role-play or decomposition case (see Running threads) |
| Write | 2 | A short design note or customer status update about the week’s build |

Each phase ends with a portfolio project. Projects marked **not skippable** feed later ones.

Six optional flagship projects in the Flagship bank add depth in security, public-sector data, motorsport, supply chain, contracts and aviation.

### Where you start

Your platform, AWS, Terraform and air-gapped install experience already covers much of Phase 4, so that phase moves fastest. The biggest gaps to close are production Python (classes, packaging, testing, async), SQL and data modelling, LLM evals, and the customer-facing rounds.

## Portfolio standard

Every project ships two ways: live on AWS and as a one-command self-hosted install. A hiring manager can click a link, or clone the repo and run it. A project isn’t done until it meets every line below.

| Requirement | Standard |
| --- | --- |
| Live on AWS | A public HTTPS URL on your own domain, behind a demo login or key, with an AWS Budgets alert |
| Self-hosted | `docker compose up` on a laptop, plus a Helm chart for Kubernetes (k3s on a home server is enough) |
| Infrastructure as code | Terraform for every AWS resource; one command to deploy and one to tear down |
| Real data | Public datasets or live public APIs, with mocks only for failures you inject on purpose |
| Evidence | Tests and evals running in GitHub Actions, with results shown in the README |
| The story | The README reads as a case study: problem, approach, architecture diagram, measured result, what you would do next — plus a 3-minute demo video |
| Cost control | Scale to zero where possible (Lambda, ECS at zero tasks, a scheduled shutdown), and a local-model option for LLM projects so the self-hosted version needs no API key |

Pin the five finished repos on your GitHub profile in project order, so they read as one engagement from integration to handover.

## Phase 1 (Weeks 1–6): Production Python

Goal: write Python a customer’s engineers would happily inherit — typed, tested, packaged and resilient to flaky systems. FDE coding rounds use practical tasks with messy inputs (parsing, rate limiters, backoff), and they score clean, tested code over clever algorithms.

| Week | Topic | Python you learn | Deliverable |
| --- | --- | --- | --- |
| 1 | Toolchain and project layout | uv, pyproject.toml, src layout, ruff, pre-commit, Git branching, Typer CLIs | A packaged CLI that profiles a messy CSV (row counts, nulls, bad dates) |
| 2 | Modelling data in code | Classes, dataclasses, type hints, Protocols, enums, Pydantic v2 validation | Typed config and record models that reject bad customer data with clear errors |
| 3 | Testing like you mean it | pytest, fixtures, parametrize, mocking, Hypothesis property tests, coverage | Full test suite for weeks 1–2, run in GitHub Actions |
| 4 | Talking to other people’s APIs | httpx, pagination, retries with exponential backoff and jitter, timeouts, OAuth2 client credentials | A reusable API client library with retry and token refresh |
| 5 | Concurrency | asyncio, async httpx, queues, semaphores, threads vs processes, streaming responses | An async job queue with a token-bucket rate limiter |
| 6 | Building services | FastAPI, dependency injection, API-key and JWT auth, background tasks, OpenAPI docs, Docker | Phase project P1 |

### P1: Integration Gateway (not skippable)

A FastAPI service that sits in front of two deliberately flaky mock APIs (one paginated REST, one that rate-limits and times out). It normalises their records into one Pydantic schema and exposes a clean, authenticated API.

- [ ] Retries, backoff and a circuit breaker, all covered by tests
- [ ] Structured logs with a request ID on every line
- [ ] Dockerfile and docker compose that start everything with one command
- [ ] README written as a customer handover: problem, design, how to run, known limits

P1’s client and gateway become the integration layer for P2 and P3.

**Ship it.** Data: wrap two real public APIs (the GitHub REST API, which paginates and rate-limits, and the US National Weather Service API at api.weather.gov) plus one mock you can break on purpose. AWS: Lambda behind API Gateway, with Terraform. Self-hosted: docker compose.

## Phase 2 (Weeks 7–11): Data engineering and customer data integration

Goal: walk into a customer with five systems that disagree with each other and leave with one trusted model of their world. This is the core of Palantir-style FDSE work and half of most AI-lab deployments, since an LLM is only as good as the data you can feed it.

| Week | Topic | Python you learn | Deliverable |
| --- | --- | --- | --- |
| 7 | SQL in depth | PostgreSQL, CTEs, window functions, EXPLAIN plans and indexes, SQLAlchemy 2.0, psycopg | 20 graded SQL problems plus a query you made 10x faster |
| 8 | Wrangling messy data | pandas and Polars, DuckDB, dates, encodings, deduplication, Pandera validation | A cleaning pipeline for a deliberately dirty customer export |
| 9 | Pipelines and orchestration | Idempotent and incremental loads, dbt models and tests, Dagster assets, backfills | A scheduled pipeline that survives being re-run |
| 10 | Integration and data modelling | Webhooks, change data capture, OIDC and SAML basics, entity resolution with fuzzy matching, ontology design (objects, links, actions) | An ontology layer in Python over three sources |
| 11 | Operator apps | Streamlit for internal tools, role-based views, write-back actions with audit trail | Phase project P2 |

### P2: Customer 360 in a week (not skippable)

A fictional logistics company has customers in a CRM export (CSV), shipments in Postgres, and support tickets behind a REST API (reuse P1’s client). Build the pipeline that unifies them and an operator app on top.

- [ ] dbt models with tests for freshness, uniqueness and referential integrity
- [ ] Entity resolution that matches the same customer across sources, with a measured match rate
- [ ] An ontology: Customer, Shipment and Ticket objects, their links, and one action (escalate a shipment) that writes back with an audit log
- [ ] A Streamlit app an operations lead could use without help

P2’s unified data becomes the knowledge base the P3 agent works over.

**Ship it.** Data: seed the customer from the public Olist Brazilian e-commerce dataset on Kaggle (real orders, customers, sellers, reviews and delivery dates), split across the CSV, Postgres and API sources so the joins are genuinely messy. AWS: RDS Postgres, Dagster on ECS Fargate, and the Streamlit app behind a load balancer with Cognito login. Self-hosted: docker compose with Postgres, Dagster and Streamlit.

## Phase 3 (Weeks 12–21): LLMs, RAG, MCP and agents

Goal: build LLM systems you can prove work, with retrieval, MCP and agents taken to production depth (two weeks each: foundations, then what breaks in the field). AI-lab interviews probe RAG, prompting versus fine-tuning, guardrails and evals, and evaluation is what separates candidates. Every build in this phase ships with an eval suite.

| Week | Topic | Python you learn | Deliverable |
| --- | --- | --- | --- |
| 12 | LLM APIs from first principles | Anthropic and OpenAI SDKs, Amazon Bedrock, tokens and context, streaming, tool calling, cost and latency budgets | A provider-agnostic client with streaming and cost tracking |
| 13 | Structured extraction | Structured outputs into Pydantic, document parsing (PDF, email), batch APIs, retries on invalid output | An invoice and contract extractor with field-level accuracy reported |
| 14 | RAG I: foundations | Chunking strategies, embeddings, pgvector, similarity search, prompt assembly, answers with citations | Q&A over P2’s tickets and policies, every answer citing its sources |
| 15 | RAG II: production retrieval | Hybrid search with BM25, reranking, query rewriting, metadata filters, permission-aware retrieval, incremental re-indexing, retrieval metrics (recall@k, MRR) | Measurably better retrieval than Week 14, with before-and-after numbers |
| 16 | Evals | Golden datasets, error analysis, code-graded and LLM-as-judge evals, eval runs in CI, regression gates | An eval harness that fails the build when quality drops |
| 17 | MCP I: protocol and servers | Tools, resources and prompts; stdio and streamable HTTP transports; the official Python SDK; MCP Inspector; connecting to Claude Desktop and Claude Code | An MCP server exposing P2’s data, tested with Inspector |
| 18 | MCP II: production MCP | Remote servers, OAuth, least-privilege tools, tool-description poisoning and injection through tool results, rate limits, versioning, logging every call | The Week 17 server deployed remotely with auth and an audit log |
| 19 | Agents I: the loop from scratch | A tool-use loop with no framework, state and memory, stopping rules, error recovery, cost and step budgets | A from-scratch agent that uses the Week 17 MCP tools |
| 20 | Agents II: production agents | Workflows versus agents, one framework (Claude Agent SDK or LangGraph), human approval steps, guardrails, sub-agents, durable runs, trajectory evals | The same agent rebuilt on a framework, with approvals and trajectory evals |
| 21 | Phase project | Tracing, prompt versioning, latency debugging | Phase project P3 |

### P3: Support triage agent (not skippable)

For the same logistics customer, an agent reads new support tickets, looks up the customer and shipment in P2’s ontology, drafts a reply grounded in policy documents, and proposes an action (refund, reroute, escalate) that a human approves.

- [ ] An MCP server exposing P2’s data and actions as tools
- [ ] A golden set of at least 100 labelled tickets, with accuracy, groundedness and cost per ticket reported
- [ ] Guardrails: injection tests, PII redaction, and a hard block on actions over a set value without approval
- [ ] A one-page results memo written for the customer’s head of support

P3 is the system you deploy into a “customer” AWS account in Phase 4.

**Ship it.** Data: ticket wording from the public Bitext customer-support dataset on Hugging Face, attached to real Olist orders, plus policy documents you write. AWS: Bedrock, pgvector on RDS, and a public demo with per-user rate limits and a daily spend cap. Self-hosted: Ollama running an open-weight model as a drop-in provider, so it runs with no API key; the README compares eval scores for both.

## Phase 4 (Weeks 22–26): Deploying into customer environments

Goal: get your system running where the customer’s rules apply — their cloud account, their network, their security team. FDE system design rounds ask you to cover data flow, auth, observability, failure modes and rollback. This is your strongest ground, so the phase leans on Python-side skills and treats infrastructure as review.

| Week | Topic | Python you learn | Deliverable |
| --- | --- | --- | --- |
| 22 | Packaging for locked-down sites | Multi-stage Docker images, wheels and lockfiles, private PyPI mirrors and Artifactory, Helm basics, air-gapped installs | P3 installed on a machine with no internet access |
| 23 | Living in the customer’s cloud | Terraform for cross-account IAM roles, VPC endpoints and PrivateLink, Bedrock in a private VPC; a short tour of Azure OpenAI and Vertex AI | Infrastructure code for a second “customer” AWS account |
| 24 | Security and compliance | Secrets management, least privilege, PII handling, audit logs, data residency, threat modelling an LLM app, SOC 2 and HIPAA basics | A threat model and security questionnaire answered for P3 |
| 25 | Observability and reliability | OpenTelemetry in Python, structured logging, LLM tracing, SLOs, cost dashboards, canary releases and rollback | Dashboards and alerts for P3 |
| 26 | Phase project | Runbooks, incident drills | Phase project P4 |

### P4: Land it in their VPC

Deploy P3 into a separate AWS account that plays the customer. The only outbound path is Bedrock through a VPC endpoint.

- [ ] Everything created by Terraform, with an assumed role you were “granted” by the customer
- [ ] Traces from ticket arrival to approved action, plus a cost-per-ticket dashboard
- [ ] A rollback you have actually run
- [ ] A runbook and a 30-minute architecture walkthrough recorded on video

**Ship it.** AWS: as above, in the second account. Self-hosted twin: a Helm chart that installs P3 into k3s from a private registry with the network cut off, released as an air-gapped bundle (images, wheels and chart) on GitHub. This is the piece that shows off your Artifactory and locked-down-environment experience.

## Phase 5 (Weeks 27–30): Customer craft and capstone

Goal: run a whole engagement alone, from a vague request to a system people use. The open-ended decomposition round is often the hardest in the FDE loop, and jumping straight to a solution is a common reason candidates are rejected.

| Week | Focus | What you produce |
| --- | --- | --- |
| 27 | Discovery and scoping | Three recorded discovery calls (I play the customer), a problem statement, success metrics, and a one-page proposal with a thin first version |
| 28 | Prototype in 5 days | A working demo shown to the “customer” on day 5, with their feedback written up |
| 29 | Production build | Evals, deployment into the customer account, monitoring, security sign-off |
| 30 | Handover and adoption | Docs, training session, adoption metrics, a postmortem, and a 10-minute recorded demo for your portfolio |

### Capstone: Claims desk for a regional insurer

The brief arrives as one vague email: “Our claims team is drowning. Can AI help?” You find out what they actually need. A likely path joins policy data from a warehouse, claims from a SaaS API and scanned documents. Then an agent extracts, checks and routes claims, while people approve payouts.

The capstone deliberately uses every phase: P1 integration patterns, P2 pipelines and ontology, P3 extraction, retrieval, agents and evals, and P4 deployment and security. The customer will change a requirement in Week 29, because real ones do.

**The capstone requires role-play.** Its discovery calls, demo day, security review, training session and postmortem are all role-plays with me playing the insurer’s people. Each week’s tab (27–30) says when to start them and the exact phrase to use.

**Ship it.** Data: a synthetic data generator you publish with the repo (Faker for policies and claimants, templated claim PDFs with realistic scan noise), since real insurance data is private. AWS and self-hosted, both to the portfolio standard, with a public demo running on seeded data. This is the project to lead with on your CV.

## Flagship bank (optional)

Six optional flagships, each about the size of the capstone (roughly 60–80 hours), lean toward AI-lab FDE work: agents, evals and safe actions in a real domain. Start any of them once Phase 3 is done. Any one can replace the Phase 5 capstone if you would rather lead your CV with that domain. All six follow the portfolio standard. Two or three done well beat six done thinly.

| Flagship | Domain | Headline skill | Start after |
| --- | --- | --- | --- |
| A: CertOps Copilot | Security, PKI and IT ops | An agent that takes risky actions safely | Phase 3 (Phase 4 helps) |
| B: Ask the City | Public sector open data | Text-to-SQL you can prove is correct | Phase 3 |
| C: Race Engineer Agent | Motorsport | Analysis agents over live, high-volume data | Phase 3 |
| D: Supply Chain War Room | Supply chain and logistics | An agent reasoning over an ontology and an optimiser | Phase 3 (Phase 2 essential) |
| E: Contract Risk Reviewer | Legal operations | Extraction with exact citations and human review | Phase 3 |
| F: Delay Desk | Aviation | An agent plus a model you train yourself | Phase 3 |

### Picking and pacing

Pick any mix; each flagship stands alone. All six add about 360–480 hours, or 16–22 extra weeks at 22 hours a week.

Build guides with verified starter packs for **B, D, E and F** are in the **Flagship projects** tab. A and C have the briefs below only.

- **Build a shared toolkit with your first flagship:** one agent and eval harness, one Terraform deploy template, one demo UI shell. Each later flagship then takes roughly 30% less time.
- **Natural slots:** D right after Phase 2, E during Phase 3, A during Phase 4. B, C and F fit anywhere after Phase 3.
- **Apply after three are done** and build the rest while interviewing.

### Flagship A: CertOps Copilot

An agent for a platform team that finds every TLS certificate they own, ranks the risk, explains it in plain English, and renews or replaces certificates once a person approves. Hiring managers see you can let an agent touch production without it being dangerous.

- [ ] Discovery: Certificate Transparency logs via crt.sh for public certs, plus a network scanner over a lab fleet
- [ ] A lab fleet in containers (nginx and services behind a self-hosted step-ca) seeded with planted problems: near expiry, weak keys, wrong SANs, broken chains
- [ ] MCP tools for inventory, inspection, ACME renewal (step-ca and Let’s Encrypt staging) and rollback, with dry-run as the default
- [ ] Approval rules: the agent proposes, a person approves in Slack or the web UI, and every action is logged
- [ ] Evals: detection precision and recall on the planted problems, and a red-team set of prompts that try to trick it into unapproved actions (target: zero get through)

**Ship it.** AWS: ECS Fargate, with ACM as an extra target for imports (skip AWS Private CA, which costs too much for a demo). Self-hosted: docker compose with step-ca, the lab fleet and Ollama.

### Flagship B: Ask the City

Residents and city staff ask questions in plain English (“How long do pothole repairs take in my area?”), and every answer shows the query, the rows behind it and a chart. Public-sector buyers care about one thing above all: the numbers must be right.

- [ ] Data: three or more datasets from a Socrata open data portal (NYC and Chicago both use it, as do many US cities): 311 requests, building permits and budget lines
- [ ] A text-to-SQL agent over DuckDB or Postgres, with a semantic layer that defines each metric once
- [ ] Answers always cite their query and rows; the agent refuses rather than guesses when the data can’t answer
- [ ] Evals: a golden set of 150 questions with hand-checked answers, scored on whether the numbers match, plus checks that it refuses when it should
- [ ] English and Spanish, and a UI that meets accessibility standards (WCAG AA)

**Ship it.** AWS: Lambda or App Runner, Bedrock, nightly refresh from the portal API. Self-hosted: docker compose with DuckDB and Ollama.

### Flagship C: Race Engineer Agent

Ask “Should Norris have pitted two laps earlier?” and the agent pulls timing and telemetry, runs the analysis in code, and answers with charts and its reasoning. It shows you can build agents that do real analysis rather than just retrieve text.

- [ ] Data: the FastF1 Python library for historic timing and telemetry, and the OpenF1 API for near-live session data
- [ ] Tools for lap and stint analysis, tyre degradation models and undercut calculators, all written and unit-tested in Python and pandas
- [ ] A sandbox where the agent writes and runs its own analysis code safely, with time and memory limits
- [ ] Evals: 100 questions whose answers are computed directly from the data, scored on numeric accuracy and on whether its charts match its claims
- [ ] Optional: call your existing F1 race predictor as a tool, so the agent can explain its forecasts

**Ship it.** AWS: ECS with a cached telemetry store in S3, and a live mode that runs only during race weekends. Self-hosted: docker compose with Ollama.

### Flagship D: Supply Chain War Room

A planner asks “What happens if the Port of Long Beach closes for a week?” The agent runs the scenario on a model of the company’s supply network, shows which products and customers are hit, and proposes rerouting plans with their costs. This is the most Palantir-like flagship: an ontology plus an agent that reasons over it.

- [ ] Data: the US Bureau of Transportation Statistics Freight Analysis Framework for real freight flows, National Weather Service alerts as live disruption triggers, and a synthetic company (suppliers, plants, bills of materials, customers) layered on top
- [ ] A network model in NetworkX and a rerouting optimiser in OR-Tools or PuLP, both tested in plain Python before the agent sees them
- [ ] Agent tools to run scenarios, compare plans and explain trade-offs, with every number taken from a tool and never generated by the model
- [ ] Evals: 50 disruption scenarios whose best plans the optimiser has already solved; the agent must reach the same plan and explain it correctly

**Ship it.** AWS: ECS with Postgres on RDS, scenario runs as background jobs. Self-hosted: docker compose with Ollama.

### Flagship E: Contract Risk Reviewer

A legal-ops team uploads a contract, and the agent pulls out the key clauses, compares them with the company’s playbook, flags risky terms, and suggests redlines, each linked to the exact clause text. It shows careful extraction, citations, and a reviewer workflow where people stay in charge.

- [ ] Data: CUAD, the public Contract Understanding Atticus Dataset of real commercial contracts with expert clause labels
- [ ] Clause extraction into Pydantic models, a written playbook (preferred, acceptable and unacceptable positions), and a redline generator
- [ ] A review UI where a person accepts or rejects each finding, with every decision logged
- [ ] Evals: precision and recall per clause type against CUAD’s labels, plus a check that every flag cites text that really appears in the contract
- [ ] A clear notice in the app that it assists reviewers and is not legal advice

**Ship it.** AWS: S3 uploads triggering Lambda extraction, Bedrock, Postgres on RDS. Self-hosted: docker compose with Ollama.

### Flagship F: Delay Desk

An airline operations analyst asks “Why was this flight two hours late?” The agent traces the delay back through the aircraft’s earlier flights, weather and airport congestion, and a small model predicts which of tomorrow’s flights are at risk. It pairs agent work with a model you train yourself.

- [ ] Data: BTS on-time performance records (which include reported delay causes), the OpenSky Network API for aircraft positions, and aviationweather.gov for METAR and TAF weather reports
- [ ] Delay-chain tracing by tail number, so a late inbound aircraft is linked to the delays it causes downstream
- [ ] A gradient-boosted delay-risk model with a proper time-based train and test split, used by the agent as a tool
- [ ] Evals: compare the agent’s explanation of each delay with the cause the airline reported to BTS, across 200 delayed flights

**Ship it.** AWS: a nightly data pipeline into S3 and Athena, the agent on ECS. Self-hosted: docker compose with DuckDB and Ollama.

## Running threads (every week)

The customer-facing half of the job is practised every week from Week 1, not saved for the end. These threads use the 5 weekly hours set aside for drills and writing.

| Thread | Cadence | How it works |
| --- | --- | --- |
| Customer role-play | Weekly, 45 min | I play a customer tied to that week’s topic: a frustrated ops lead, a sceptical security reviewer, a VP who wants a date. You practise delivering bad news, pushing back and making commitments you can keep. |
| Decomposition case | Weekly, 45 min, timed | An open-ended prompt such as “reduce no-shows at a clinic network”. Clarify the goal, name stakeholders and metrics, map the data, split into sub-problems, propose the thinnest first version. |
| Practical coding kata | Weekly, 60 min | Interview-style tasks like a rate limiter, log parser, retrying client or small RAG pipeline, coded out loud and with tests. |
| Writing | Weekly, 2 hours | One artefact a customer would read: a design note, a status email, an incident summary or a results memo. Short, specific and decision-first. |
| STAR story bank | One new story every 3 weeks | Stories about ownership, conflict, failure and customer pushback, drawn from your real platform work and these projects. Aim for 8 by Week 28. |

Record at least one role-play and one decomposition case per phase so you can watch yourself back.

## Portfolio, interview prep and job search

By Week 30 you have four projects and a capstone that tell one story: integrate, model, build AI, deploy, hand over. Present each as an engagement, not a tech stack — the customer problem, what you built, and the measured result.

### The interview loop you are training for

The typical loop runs 5–8 stages over 3–6 weeks ([Aced/Exponent guide](https://www.aced.io/blog/forward-deployed-engineer-interview-the-definitive-2026-guide-fde)):

| Round | What it tests | Where you train it |
| --- | --- | --- |
| Hiring manager screen | Depth and ownership on 1–2 past projects | Portfolio write-ups, STAR bank |
| Coding | Practical tasks with messy inputs, clean tested code, thinking out loud | Phase 1, weekly kata |
| System design | An enterprise deployment: data flow, auth, observability, failure, rollback | Phase 4, P4 walkthrough |
| Decomposition case | Open-ended problem framing and a thin first version | Weekly cases, Phase 5 |
| Client simulation | A difficult or non-technical customer | Weekly role-play |
| Behavioural | Ownership, conflict, failure | STAR bank |
| Take-home (some companies) | 4–8 hours on an AI API, then a walkthrough | P3 and capstone |

Company differences to prepare for: Palantir leans on Foundry-style pipelines and its Ontology model, OpenAI’s take-home is followed by questions on evals and production AI, and Anthropic weights safety and mission alongside practical coding.

### Final four weeks of job prep (overlapping Phase 5)

- [ ] Week 27: Rewrite your CV around outcomes (“cut cert renewal toil by X hours a month”), not tools
- [ ] Week 28: Two full mock loops, one AI-lab and one Palantir-style
- [ ] Week 29: A specific “why this company” answer for your top 10 targets
- [ ] Week 30: Apply, starting with your 3 least-preferred companies as live practice

### Use your day job

Your cert and secret-rotation automation already involves internal customers, messy systems and security reviews. Pick one piece of work this half where you run discovery with another team and own adoption — that becomes your strongest STAR story.

## Resources

One core resource per phase is enough; the weekly lessons supply the rest.

| Phase | Core resource | Use it for |
| --- | --- | --- |
| 1 | *Fluent Python* (Luciano Ramalho) | The data model, typing, async |
| 1 | *Architecture Patterns with Python* (Percival and Gregory) | Clean service structure, testing seams |
| 2 | *Designing Data-Intensive Applications* (Martin Kleppmann) | How data systems fail and why |
| 2 | dbt and Dagster official docs | Pipeline practice |
| 3 | *AI Engineering* (Chip Huyen) | RAG, evals, agents, production trade-offs |
| 3 | Anthropic, OpenAI and Bedrock API docs | Tool use, structured outputs, MCP |
| 4 | AWS Well-Architected Security Pillar; OpenTelemetry Python docs | Customer-account security and tracing |
| 5 | *The Trusted Advisor* (Maister, Green and Galford) | Earning a customer’s trust fast |

### Sources

- [Forward Deployed Engineer Skills Employers Ask For: A 2026 Job-Posting Analysis](https://interviewkickstart.com/blogs/articles/forward-deployed-engineer-skills-job-posting-analysis) — Interview Kickstart
- [Forward Deployed Engineer Interview: The Definitive 2026 Guide](https://www.aced.io/blog/forward-deployed-engineer-interview-the-definitive-2026-guide-fde) — Aced (formerly Exponent)
- [What Is a Forward Deployed Engineer? Complete 2026 Guide](https://ocpd.georgiasouthern.edu/blog/2026/08/05/what-is-a-forward-deployed-engineer-complete-2026-guide/) — Exponent, via Georgia Southern
