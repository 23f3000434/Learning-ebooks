# Delivering AI Systems for Customers

## Where we are

Chapter 3 connected to the customer's systems and data. This chapter delivers AI systems on top of them, applying Books 10–11 in a customer setting: choosing use cases with measurable value, a delivery method from prototype to production, human-in-the-loop design, choosing models and platforms under customer constraints, and measuring value after launch.

Ideas this chapter uses:

- **Evaluation set built with the customer**: real examples labelled by the customer's experts (Book 10, Chapter 6).
- **Human-in-the-loop**: routing uncertain or risky outputs to a person for review (Book 11, Chapter 2).
- **Baseline**: the measured performance of the current process, needed to prove improvement.

## The problem

Many organizations want AI and are disappointed by their first attempts: a chatbot that hallucinates policy, a pilot that impressed in a demo but was never used, a proof of concept that security never approved. Today a large share of FDE work — especially at AI companies — is turning foundation models into **reliable systems that people inside real organizations actually use**. Books 10 and 11 taught the techniques; this chapter covers applying them in a customer's world.

## First principle: the deliverable is a changed workflow with measured results, not a model call

## Choosing AI use cases with customers

Good first AI use cases share traits:

| Trait | Example |
|---|---|
| High volume of language-heavy work | Reading documents, emails, tickets, contracts, reports |
| Clear quality criteria | Fields extracted correctly; ticket routed to the right team |
| Human review is natural | Analyst approves a draft; agent edits a reply |
| Data is accessible | Documents and systems can be connected within weeks |
| Errors are recoverable | Wrong suggestion is caught before it causes harm |

Common patterns: document processing and extraction; support assistance (drafts, summaries, routing); internal knowledge assistants over policies and documentation; report and analysis generation; code assistance for internal teams; agents automating multi-step back-office processes with approvals.

## The delivery method

```text
1. Collect real examples (with permission) and define success with users
2. Build an eval set before building the system (Book 10, Ch. 6)
3. Prototype the simplest approach (single prompt or workflow) on real data; measure
4. Iterate on context, prompts, retrieval, tools — measured against the eval set
5. Design the human workflow: where people review, approve, correct
6. Productionize: integrations, permissions, logging, monitoring, cost controls, security review
7. Pilot with real users; measure business metrics against the baseline
8. Roll out, train, hand over; keep monitoring and improving
```

### Build the eval set with the customer

Domain experts know what "correct" means. Ask them to provide or label 50–200 examples, including hard and edge cases. This also builds trust: when the system reaches agreed accuracy on *their* examples, stakeholders believe the results.

```text
Eval set: 150 historical claims, labeled by 3 senior analysts
Metrics: field-level accuracy (per field), routing accuracy, "needs human" detection recall
Baseline: analysts' historical routing accuracy 93%
Target for pilot: fields ≥ 97% after review, routing suggestions ≥ 90% accepted
```

### Put the customer's knowledge into context

Models know the world, not the customer. Most quality gains come from context engineering:

- Glossaries of internal terms, product codes and abbreviations.
- Policies and procedures (retrieved per question or included with caching).
- Worked examples from their experts (few-shot).
- Structured data via tools (customer records, inventory, policy details).
- Explicit rules for edge cases experts handle intuitively — discover them by reviewing failures with experts.

### Connect to their systems safely

- Use MCP servers or tools that wrap their APIs with **the user's permissions** — an assistant must never reveal documents the user could not open.
- Start read-only; add write actions with approval steps once trust is established.
- Log every tool call for audit.

!!! challenge "Checkpoint: an eval with customer labels"
    For an extraction or classification use case, create 50 labelled examples (realistic ones if you have no customer), measure a baseline (manual time or a simple rule), and run an LLM approach. You are ready to continue if you can report accuracy per field and the share of cases routed to human review at a chosen confidence threshold.

## Human-in-the-loop design

| Level | Example | When |
|---|---|---|
| **Assist** | AI drafts; human writes the final version | Early stages, high-stakes content |
| **Review** | AI produces the result; human approves or edits each one | Most production deployments |
| **Exception handling** | AI handles confident cases automatically; uncertain cases go to humans | After strong eval and pilot results, for low-risk actions |
| **Autonomous with audit** | AI acts; humans sample and audit | Only for low-risk, reversible actions with monitoring |

Design the review UI carefully: show sources and reasons, highlight uncertain fields, make corrections fast (keyboard shortcuts), and capture corrections as new eval data.

## Choosing models and platforms for customers

| Consideration | Questions |
|---|---|
| **Data residency and compliance** | Must data stay in a region or cloud? Use the provider's regional options or the customer's cloud platform (for example Claude via Amazon Bedrock, Google Cloud Vertex AI or Microsoft Foundry) |
| **Data retention and training** | What do providers retain, for how long; is customer data used for training (enterprise terms typically exclude this — verify) |
| **Quality vs cost vs latency** | Measure candidate models on the customer's eval set; choose tiers per task |
| **Existing agreements** | Customers often prefer models available through their existing cloud contracts |
| **Operational fit** | Rate limits, quotas, regional availability, support |

## Measuring value

Report outcomes in business terms, compared with the baseline:

```text
Pilot results (motor claims, 10 analysts, 2 weeks, 2,840 claims)
- Median handling time: 9.0 → 3.8 min (−58%)
- Routing errors: 7.1% → 1.6%
- Field accuracy after review: 98.4%; analysts edited 11% of AI-filled fields
- Analyst satisfaction: 8.1/10 ("I review instead of typing")
- Cost: ₹2.10 per claim in model usage
Projected annual impact at full rollout (40 analysts): ~19,000 analyst-hours saved
```

## Change management

Technology is the easy part; adoption is hard.

- Involve end users from discovery; let them shape the review UI.
- Find champions on the customer team who demonstrate it to peers.
- Train users with real examples; explain what the system is good and bad at.
- Make feedback easy and visible ("you reported X; we fixed it this week").
- Address fears directly: what changes in people's jobs, and what does not.
- Plan ownership after you leave: who monitors quality, updates prompts and knowledge, and handles incidents.

## Typical pitfalls

| Pitfall | Prevention |
|---|---|
| Demo on curated examples, failure on real data | Eval on real, messy data from day one |
| "Chatbot for everything" with vague scope | Specific workflow with measurable outcome |
| Security review starts after the build | Start it in week one, with a data-flow diagram |
| Accuracy debated by anecdotes | Agreed eval set and metrics |
| Pilot without baseline | Measure the current process before launch |
| No owner after handover | Train the customer team; runbooks; monitoring dashboards |

## What comes next

Technical delivery is only half the job. The customer must understand progress, trust the results and make decisions. Chapter 5 covers communication, stakeholders, demos, scope management and escalations.

!!! summary "Chapter summary"
    - The deliverable is a changed workflow with measured results.
    - Choose high-volume, language-heavy, reviewable use cases with accessible data.
    - Build eval sets with the customer's experts before building; iterate on context, prompts, retrieval and tools against them.
    - Design human-in-the-loop levels deliberately; capture corrections as data.
    - Choose models and platforms for compliance, quality, cost and fit; report value against a baseline.
    - Invest in change management and ownership after handover.

!!! exercise "Exercises"
    1. Pick a document-heavy process (admissions forms, invoices, research papers). Build an eval set of 50 labeled examples and a first extraction prototype; report per-field accuracy.
    2. Design the review UI for that process on paper: what does the reviewer see, and how do they correct quickly?
    3. Write a pilot results summary in the format above, using your prototype's numbers and estimated time savings.

!!! quiz "Quiz"
    1. Why does an AI pilot that impresses in a demo often fail to be adopted? Name two causes and fixes.
    2. Model accuracy is 92% per document. Should every output be reviewed by a human? Describe a better design.
    3. How do you prove the value of the system three months after launch?
    4. The customer's security team forbids sending data to external APIs. What options remain?
    5. What should happen when the model's output is wrong in production?
