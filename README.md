# Forward Deployed Engineer curriculum (Python)

A 30-week, Python-first programme from scripting-level Python to interview-ready for
Forward Deployed Engineer roles at AI labs and Palantir-style data companies: integration,
data pipelines, LLM APIs, RAG, MCP, agents, evals, deployment into a customer's cloud,
security, observability, and a capstone engagement from discovery to handover.

Start with the [curriculum overview](curriculum/00-overview.md).

## How it is laid out

- `curriculum/` — every lesson as Markdown, exported from the curriculum doc:
  lessons, exercises with hints and solutions, the staged build, role-play, decomposition
  case, writing task and a "Done when" list for each week.
- `weeks/` — one starter pack per week: code with TODOs, tests, data, and `solutions/`.
  Each pack's README says how to start and how many tests fail at the start.
- `flagships/` — starter packs for four optional flagship projects.

Weeks 2, 3 and 5 are overlays applied on top of the previous week's finished project;
their READMEs explain how. Some later weeks install earlier work from your own GitHub
repos (`llmdesk`, `relay`, `shipfast-mcp`, `claimdesk`) by tag: push and tag each one as
you finish it, or point the dependency at a local path while you work.

**Solutions are included.** Try each TODO first; open the solution to check, not to start.

## Weeks

| Week | Lesson | Starter pack |
|---|---|---|
| 1 | [Toolchain and project layout](curriculum/weeks/week-01-toolchain-and-project-layout.md) | [`week01-csvprof`](weeks/week01-csvprof) |
| 2 | [Modelling data in code](curriculum/weeks/week-02-modelling-data-in-code.md) | [`week02-csvprof`](weeks/week02-csvprof) |
| 3 | [Testing like you mean it](curriculum/weeks/week-03-testing-like-you-mean-it.md) | [`week03-csvprof`](weeks/week03-csvprof) |
| 4 | [Talking to other people’s APIs](curriculum/weeks/week-04-talking-to-other-people-s-apis.md) | [`week04-relay`](weeks/week04-relay) |
| 5 | [Concurrency](curriculum/weeks/week-05-concurrency.md) | [`week05-relay-async`](weeks/week05-relay-async) |
| 6 | [Building services (P1: Integration Gateway)](curriculum/weeks/week-06-building-services-p1-integration-gateway.md) | [`week06-p1-gateway`](weeks/week06-p1-gateway) |
| 7 | [SQL in depth](curriculum/weeks/week-07-sql-in-depth.md) | [`week07-sqlgym`](weeks/week07-sqlgym) |
| 8 | [Wrangling messy data](curriculum/weeks/week-08-wrangling-messy-data.md) | [`week08-tidy`](weeks/week08-tidy) |
| 9 | [Pipelines and orchestration](curriculum/weeks/week-09-pipelines-and-orchestration.md) | [`week09-shipflow`](weeks/week09-shipflow) |
| 10 | [Integration and data modelling](curriculum/weeks/week-10-integration-and-data-modelling.md) | [`week10-brightline`](weeks/week10-brightline) |
| 11 | [Operator apps, and P2: Customer 360](curriculum/weeks/week-11-operator-apps-and-p2-customer-360.md) | [`week11-p2-c360`](weeks/week11-p2-c360) |
| 12 | [LLM APIs](curriculum/weeks/week-12-llm-apis.md) | [`week12-llmdesk`](weeks/week12-llmdesk) |
| 13 | [Structured extraction](curriculum/weeks/week-13-structured-extraction.md) | [`week13-docex`](weeks/week13-docex) |
| 14 | [RAG I, foundations](curriculum/weeks/week-14-rag-i-foundations.md) | [`week14-kb`](weeks/week14-kb) |
| 15 | [RAG II, production retrieval](curriculum/weeks/week-15-rag-ii-production-retrieval.md) | [`week15-kb-v2`](weeks/week15-kb-v2) |
| 16 | [Evals](curriculum/weeks/week-16-evals.md) | [`week16-evalkit`](weeks/week16-evalkit) |
| 17 | [MCP I: the protocol and your first server](curriculum/weeks/week-17-mcp-i-the-protocol-and-your-first-server.md) | [`week17-shipfast-mcp`](weeks/week17-shipfast-mcp) |
| 18 | [MCP II: production MCP](curriculum/weeks/week-18-mcp-ii-production-mcp.md) | [`week18-shipfast-mcp-v2`](weeks/week18-shipfast-mcp-v2) |
| 19 | [Agents I: the loop from scratch](curriculum/weeks/week-19-agents-i-the-loop-from-scratch.md) | [`week19-shipagent`](weeks/week19-shipagent) |
| 20 | [Agents II: production agents](curriculum/weeks/week-20-agents-ii-production-agents.md) | [`week20-shipgraph`](weeks/week20-shipgraph) |
| 21 | [Phase project P3: the support triage agent](curriculum/weeks/week-21-phase-project-p3-the-support-triage-agent.md) | [`week21-p3-triage`](weeks/week21-p3-triage) |
| 22 | [Packaging for locked-down sites](curriculum/weeks/week-22-packaging-for-locked-down-sites.md) | [`week22-airgap-kit`](weeks/week22-airgap-kit) |
| 23 | [Living in the customer’s cloud](curriculum/weeks/week-23-living-in-the-customer-s-cloud.md) | [`week23-custcloud`](weeks/week23-custcloud) |
| 24 | [Security and compliance](curriculum/weeks/week-24-security-and-compliance.md) | [`week24-trustkit`](weeks/week24-trustkit) |
| 25 | [Observability and reliability](curriculum/weeks/week-25-observability-and-reliability.md) | [`week25-opsview`](weeks/week25-opsview) |
| 26 | [Phase project P4: land it in their VPC](curriculum/weeks/week-26-phase-project-p4-land-it-in-their-vpc.md) | [`week26-p4ops`](weeks/week26-p4ops) |
| 27 | [Discovery and scoping](curriculum/weeks/week-27-discovery-and-scoping.md) | [`week27-scopekit`](weeks/week27-scopekit) |
| 28 | [Prototype in 5 days](curriculum/weeks/week-28-prototype-in-5-days.md) | [`week28-claimdesk`](weeks/week28-claimdesk) |
| 29 | [Production build](curriculum/weeks/week-29-production-build.md) | [`week29-claimprod`](weeks/week29-claimprod) |
| 30 | [Handover and adoption](curriculum/weeks/week-30-handover-and-adoption.md) | [`week30-adoptkit`](weeks/week30-adoptkit) |

## Flagship projects

| | Guide | Starter pack |
|---|---|---|
| B | [Ask the City](curriculum/flagships/flagship-b-ask-the-city.md) | [`flagship-b-askcity`](flagships/flagship-b-askcity) |
| D | [Supply Chain War Room](curriculum/flagships/flagship-d-supply-chain-war-room.md) | [`flagship-d-warroom`](flagships/flagship-d-warroom) |
| E | [Contract Risk Reviewer](curriculum/flagships/flagship-e-contract-risk-reviewer.md) | [`flagship-e-redline`](flagships/flagship-e-redline) |
| F | [Delay Desk](curriculum/flagships/flagship-f-delay-desk.md) | [`flagship-f-delaydesk`](flagships/flagship-f-delaydesk) |

## Requirements

Python 3.12+ and [uv](https://docs.astral.sh/uv/), on macOS or Windows with WSL. Weeks 7,
11, 14 and 15 also need PostgreSQL (Docker Compose files are included where used). No
model API key is needed to run any test; the lessons say when to use one.

## Role-play

Every week has a customer role-play and a decomposition case run with Claude, started
with the phrase in that week's lesson. In the capstone (Weeks 27–30) they are required:
the discovery calls, demo day, security review, training session and postmortem.
