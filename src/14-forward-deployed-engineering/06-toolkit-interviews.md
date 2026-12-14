# The FDE Toolkit, Case Studies and Interview Preparation

## Where we are

Chapters 1–5 covered the whole FDE engagement. This final chapter collects what makes an FDE fast in unfamiliar environments (a portable technical core and reusable assets), debugging inside customer systems, case studies of real engagement patterns, and how FDE interviews are run and how to prepare.

Ideas this chapter uses:

- **Portable core**: tools and skills you can use anywhere quickly: SQL, Python or TypeScript scripting, HTTP debugging, Docker, cloud consoles and LLM APIs.
- **Reusable asset**: templates and code from past engagements (evaluation harnesses, connectors, deployment templates).
- **Case interview**: an interview where you work through a customer scenario aloud.

## The problem

FDEs must be productive in unfamiliar environments within days, often with limited access and time. Having a personal toolkit, reusable assets and practised problem-solving patterns makes the difference. Getting the job also requires a different interview preparation than standard software roles.

## First principle: be fast in unfamiliar territory by mastering a portable core

## The portable technical core

| Skill | Why it matters | Practise with |
|---|---|---|
| **Python and TypeScript scripting** | Quick data transforms, API clients, prototypes, glue code | Write small tools weekly |
| **SQL** (window functions, CTEs, joins, profiling) | Every customer has data in databases and warehouses | Analyze public datasets |
| **HTTP and APIs** (curl, auth flows, pagination, webhooks) | Integrations are constant | Integrate three public APIs |
| **Linux, shell, networking basics** (DNS, TLS, proxies, firewalls) | Debugging deployments in locked-down networks | Book 00 and 08 exercises |
| **Docker, Terraform, one cloud deeply** | Deploying into customer environments | Project 10 |
| **AI engineering** (prompting, RAG, evals, tools, agents) | Central in AI companies' deployments | Projects 11 and 12 |
| **Quick internal UIs** (React/Next.js, Streamlit, Retool-style tools) | Review interfaces and dashboards for users | Build one in a day |
| **Debugging unknown systems** | Read logs, trace requests, form and test hypotheses | Fix bugs in open-source projects |

## Reusable assets

Experienced FDEs carry templates so each engagement starts ahead:

- Discovery question list and workshop agenda.
- Project brief / pilot template with success criteria.
- Security-review package: architecture diagram templates, data-flow descriptions, standard answers.
- Integration starter: resilient API client, schema validation, quarantine and checkpoint utilities.
- Eval harness for AI use cases (dataset format, graders, report generation).
- Deployment modules (Terraform, Helm) for common customer environments.
- Status update and pilot-results templates.

## Debugging in customer environments

```text
1. Reproduce: exact inputs, user, time, environment
2. Observe: logs, metrics, traces, network captures (with permission); compare with a working case
3. Hypothesize: list likely causes (data change? permissions? network? version? rate limit?)
4. Test the cheapest hypothesis first; change one thing at a time
5. Fix, verify with the customer, add monitoring or a test so it cannot silently recur
6. Write it down (runbook / knowledge base)
```

Common culprits in enterprise environments: TLS interception by corporate proxies (certificate errors), firewalls blocking egress, expired credentials, time-zone and locale differences, changed export formats, rate limits, and permissions that differ between test and production accounts.

!!! challenge "Checkpoint: debug without your usual tools"
    Debug an API integration using only `curl`, `jq`, logs and a browser's DevTools: find why a sample request fails (for example a wrong content type, an expired token or a schema mismatch). You are ready to continue if you can state the cause with evidence (the exact request and response) in under 15 minutes.

## Case studies

The three case studies below are illustrative composites of common FDE situations, not accounts of specific companies; the numbers show the kind of results to measure and report.

## Case study 1: The knowledge assistant nobody used

*Situation*: A bank deployed an internal policy assistant. Accuracy in testing was good, but usage dropped to near zero within a month.

*Discovery*: Shadowing showed employees needed answers **inside** their case-management tool while on calls, not in a separate chat app. Answers were also too long to read during a call.

*Actions*: Embedded the assistant as a side panel in the case tool; changed the prompt to give a two-line answer first with a citation, details on expand; added "suggested questions" based on the open case type.

*Result*: Weekly active users rose from 40 to 1,100; average handling time for policy questions fell by 35%.

*Lesson*: Accuracy is necessary but not sufficient — fit the workflow.

## Case study 2: The integration that kept breaking

*Situation*: A nightly sync from a manufacturer's ERP failed every few weeks, causing wrong inventory figures.

*Discovery*: The ERP's CSV export changed with regional settings (decimal commas), occasional partial files arrived when the export job overran, and a column was renamed after an ERP upgrade.

*Actions*: Schema and locale validation with clear errors; a "complete" marker file before processing; reconciliation of row counts and totals; alerts to both the customer's IT and the FDE team; a runbook for the IT team.

*Result*: Zero silent data errors in the following six months; the IT team handled two format changes themselves using the runbook.

*Lesson*: Design for change and make failures loud and actionable.

## Case study 3: Scoping an agent

*Situation*: A logistics company asked for "an AI agent that handles all customer emails".

*Discovery*: 60% of emails were shipment-status questions; 15% were address changes; the rest varied widely. Address changes had compliance requirements.

*Actions*: Phase 1: a workflow (not a free agent) that classified emails, looked up shipment status via an API tool, and drafted replies for agent approval. Phase 2: address changes with mandatory human approval and audit. The rest stayed with humans, with AI summaries.

*Result*: 52% of emails resolved with one-click approval; response time from 6 hours to 40 minutes.

*Lesson*: Use the least autonomy that achieves the outcome; expand with evidence.

## Interviewing for FDE roles

FDE interview loops usually combine:

| Round | What it tests | How to prepare |
|---|---|---|
| **Coding** | Practical programming: data manipulation, APIs, parsing, sometimes algorithms | Practise realistic tasks (parse logs, transform JSON, call an API with pagination) as well as standard problems |
| **Decomposition / case interview** | Turning a vague customer problem into a plan | Practise with prompts like the ones below; think aloud; structure your answer |
| **System design** | Architecture for integrations, data pipelines, AI systems | Books 03, 06, 10, 11; focus on data flows, security, failure handling |
| **Customer scenario / role-play** | Communication, discovery, handling pushback | Practise with a friend playing a customer |
| **Behavioral** | Ownership, ambiguity, conflict, learning | STAR stories (Book 15C) |
| **Take-home or practical** | Build something useful quickly (often with an AI API) | Projects 11–12; keep a polished template |

### Practice decomposition prompts

1. "A hospital wants to reduce the time doctors spend on discharge summaries. How would you approach it?"
2. "A retailer has inventory data in three systems that disagree. Design a solution."
3. "A government agency wants to search 20 years of scanned documents. They cannot send data outside their data center."
4. "A customer says our AI assistant gives wrong answers about their products 20% of the time. What do you do in your first week?"

A strong answer structure:

```text
1. Clarify: users, current process, volume, constraints, success metric (ask questions!)
2. Frame: the core problem and what would be valuable first
3. Options: 2–3 approaches with trade-offs (simple → ambitious)
4. Plan: pilot scope, data needed, evaluation, human-in-the-loop, security
5. Risks: what could go wrong and mitigations
6. Measurement: how you prove value; next phases
```

## What comes next

Book 14 is complete. The final books of Part I are interview question banks: Book 15A for frontend, 15B for backend and system design, and 15C for AI, FDE, coding and behavioural interviews.

!!! summary "Book 14 summary"
    You understand the forward deployed engineer's role: delivering specific customer outcomes by building in their real environment. You can run discovery with the right stakeholders and questions, frame problems with numbers, validate feasibility on real data and scope pilots; integrate with enterprise identity, APIs, files, databases and warehouses defensively; handle messy data, deployment models and security reviews; deliver AI systems with customer-built eval sets, context engineering, human-in-the-loop design and measured value; communicate through status updates, demos, scope conversations and escalations; and prepare a toolkit and interview approach for the role. Next: **Books 15A–C — Interview Question Banks**.

!!! exercise "Exercises"
    1. Answer the four decomposition prompts out loud in 15 minutes each, recording yourself; review against the answer structure.
    2. Build your FDE starter kit repository: resilient API client, data profiling queries, eval harness and status-update template.
    3. Write a case study (in the format above) for a problem you solved for someone else.

!!! quiz "Quiz"
    1. In case study 1, the knowledge assistant was accurate but unused. What was the root cause and what fixed it?
    2. List the five tools or skills you would want to use within your first hour in any customer environment.
    3. In an FDE case interview, the customer "wants AI to reduce support costs". Outline your first 10 minutes.
    4. How do you turn one customer's custom work into something reusable for the product?
    5. Why do FDE interviews test communication as heavily as coding?
