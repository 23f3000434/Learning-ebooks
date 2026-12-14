# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## What a Forward Deployed Engineer Does

**Checkpoint.** If the milestone is a document rather than something users try, the plan is too slow.

1. Solutions engineers mostly support sales (demos, technical questions) and hand off; product engineers build the general product for many customers; FDEs build and deploy working solutions inside specific customers and feed learnings back to the product.
2. Understand the workflow and the problem behind the request (who, what task, what it costs today), then decide whether a chatbot is the right solution.
3. Features can ship without changing anything; outcomes (hours saved, errors reduced) show the customer value, justify renewal and guide priorities.
4. Discovery and problem framing with non-technical people, working in unfamiliar and restricted environments, and clear communication with executives; also fast prototyping.
5. Travel, context switching and pressure from many stakeholders. Strong FDEs build reusable assets, set clear scope and expectations, and document decisions to avoid rework.

## Discovery, Problem Framing and Scoping

**Checkpoint.** Technology in a problem statement means you have jumped to a solution.

1. Managers describe the process as designed; the workers know the real steps, exceptions, workarounds and where the time actually goes.
2. For example: "Reduce median time from invoice receipt to ERP entry from 2 days to 4 hours, with field-level accuracy at or above 98%, measured over 4 weeks."
3. When trust, access or data quality are not yet established: a quick, visible win earns access and credibility for the larger project.
4. Accuracy on a representative sample (including bad scans and unusual formats), the share of documents needing human review, latency and cost per document, and whether required data access is possible.
5. Deliverables with acceptance criteria, explicit out-of-scope items, responsibilities of each side (data access, environments, reviewers), timeline and a change-request process.

## Enterprise Integrations, Data and Deployment Environments

**Checkpoint.** Quantified data problems help set realistic expectations with the customer early.

1. Pick up files from an agreed location on a schedule, validate schema and row counts, load idempotently (by file ID and row keys), keep raw files, alert on missing or malformed files, and reconcile totals.
2. SSO handles login; SCIM provisions and deprovisions users and groups automatically, so leavers lose access immediately and roles stay in sync.
3. Build a normalisation and matching step (rules plus fuzzy matching), create a master mapping reviewed by the customer, and route new unmatched names to a review queue.
4. Use a model available inside their cloud (for example through their cloud provider's managed model service in the same region) or self-hosted open-weight models, plus private endpoints; check that model quality is sufficient for the task.
5. Data flows and storage, encryption, access controls and SSO, logging, sub-processors, incident response and compliance certifications. Prepare an architecture diagram, data-flow description and a completed questionnaire before the review.

## Delivering AI Systems for Customers

**Checkpoint.** Per-field accuracy and review rate are what operations teams actually plan around.

1. It does not fit the real workflow (extra steps, separate tool) and users do not trust it. Integrate into the tools people already use and show sources, confidence and an easy correction path.
2. No. Route by confidence and risk: auto-accept high-confidence, low-risk outputs, review low-confidence or high-value ones, and sample-check accepted ones to monitor accuracy.
3. Compare measured outcomes against the baseline: time per task, throughput, error rates, review rates and cost, with logs as evidence; report in business terms.
4. Models hosted in the customer's own cloud account or region, self-hosted open-weight models inside their network, or data anonymisation before external calls if policy permits.
5. Users can correct it easily; corrections are logged and added to the evaluation set; the error is analysed by type, and prompts, retrieval or routing are improved and re-evaluated.

## Communication, Stakeholders and Delivery

**Checkpoint.** Executives read the first lines; put status and the request there.

1. For example: "Status: amber. Launch moves from 12 to 19 March because the customer's ERP API rejects 8% of records. We need your API team for a 30-minute call this week to fix the schema mismatch."
2. Acknowledge the value, explain the impact on scope and date, and offer options (swap with a lower-priority item, schedule after launch as a change request); record the decision.
3. Their own data and workflow, a real user doing a real task, measured results compared with today, and honest limitations.
4. Understand the facts and their concern directly, acknowledge it, share a clear plan with dates and owners, and agree on a check-in cadence; inform your VP of the plan.
5. Teams change and memories differ; the log shows why choices were made and who agreed, preventing repeated debates and disputes.

## The FDE Toolkit, Case Studies and Interview Preparation

**Checkpoint.** Evidence (exact request and response) is what makes a diagnosis convincing to a customer's team.

1. It did not fit the workflow or was not trusted (users had to leave their tools, and answers lacked sources). Integrating into existing tools with citations and involving users in design drove adoption.
2. For example: terminal with `curl` and `jq`, SQL access to sample data, a scripting language, browser DevTools, and access to logs; plus an LLM API key for quick prototypes.
3. Ask about support volumes, ticket types, current costs and resolution times, tools in use, success metrics and constraints (data, security), then propose a first narrow use case with a measurable goal.
4. Find the general pattern, separate customer-specific configuration from shared logic, document it, and propose it to the product team with evidence of demand from several customers.
5. The job depends on understanding non-technical stakeholders, explaining trade-offs and gaining trust; technical skill alone does not deliver outcomes in customer settings.
