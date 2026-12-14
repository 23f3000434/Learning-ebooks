# What a Forward Deployed Engineer Does

## Where we are

Books 00–13 taught you to build software and products end to end. A forward deployed engineer (FDE) applies all of it directly with customers: inside their organisations, on their data and systems, to deliver a measured business outcome, often with AI (Books 10–11). This book covers the role, discovery, enterprise integrations, delivering AI systems, communication and interview preparation.

How this book is built:

- Chapter 1: what an FDE does and how the role differs from others.
- Chapter 2: discovery, problem framing and scoping.
- Chapter 3: enterprise integrations, data and deployment environments.
- Chapter 4: delivering AI systems for customers.
- Chapter 5: communication, stakeholders and delivery.
- Chapter 6: the toolkit, case studies and interviews.

Ideas this chapter uses:

- **Stakeholder**: anyone affected by or able to block a project: users, managers, IT, security, legal, budget owners.
- **Business outcome**: a measurable result such as hours saved, error rate reduced or revenue gained, rather than features shipped.
- **Full-stack breadth**: the frontend, backend, cloud and AI skills from Books 01–11.

## The problem

Powerful software — data platforms, AI models, developer tools — often fails to deliver value inside real organizations. Not because the product is weak, but because every customer has messy data, legacy systems, security rules, unclear requirements and busy people. Someone has to bridge the gap between what the product can do and what the customer actually needs, by writing real code in the customer's real environment. That person is the **forward deployed engineer (FDE)**.

## First principle: an FDE is an engineer whose product is the customer's outcome

A product engineer ships features for thousands of customers. An FDE ships **outcomes for specific customers**: a working integration, a deployed AI workflow, a migrated dataset, a measurable business improvement — and brings what they learn back to the product team.

## Origins and today

The title was popularized by Palantir, which embedded engineers with government and enterprise customers to configure and extend its platforms on site. Since then, and especially with the rise of AI, many companies hire for the role — AI model providers, AI application startups, data and infrastructure companies, and enterprise software vendors. Titles vary: forward deployed engineer, deployment engineer, solutions engineer or architect, customer engineer, applied AI engineer, field engineer. Responsibilities differ between companies, so always read the job description closely.

## How the role compares

| Role | Main focus | Writes production code? | Customer-facing? |
|---|---|---|---|
| **Software engineer (product)** | Features for all customers | Yes, a lot | Rarely |
| **Forward deployed engineer** | Outcomes for specific customers, using and extending the product | Yes — integrations, pipelines, apps, agents, prototypes | Constantly |
| **Solutions engineer / sales engineer** | Technical side of the sales process: demos, proofs of concept, answering technical questions | Some (demos, POCs) | Constantly, pre-sale |
| **Solutions architect** | Designing how a customer should adopt the platform | Some | Yes |
| **Technical consultant** | Delivering projects for clients, often billed by time | Varies | Yes |
| **Support engineer** | Resolving issues after deployment | Some (scripts, fixes) | Yes, reactive |

FDEs typically work across the lifecycle: helping in late-stage sales with technical proofs, leading deployment and integration, and staying engaged until the customer gets value — then expanding usage.

!!! challenge "Checkpoint: map an engagement"
    Pick a realistic customer problem (for example, a logistics company where staff copy data from emailed PDFs into an ERP). Write the stakeholders, the current workflow with time per step, the target outcome with a number, and the first two-week milestone. You are ready to continue if the outcome is measurable and the milestone ends with something real users can try.

## A typical engagement

```text
Week 0   Discovery: meet stakeholders, understand workflows, data and constraints; define success
Week 1   Access: accounts, VPN/SSO, data samples, security review started
Week 2–3 Prototype on real data; demo to users; adjust
Week 4–8 Build for production: integrations, pipelines, evals, permissions, monitoring
Week 8+  Rollout to users, training, measure outcomes, hand over, feed learnings to product
```

## A day in the life

- 09:00 Stand-up with the customer's operations team; review yesterday's pilot metrics.
- 10:00 Debug a failing data sync: the customer's ERP export changed a column format.
- 11:30 Workshop with claims analysts to map how they handle exceptions.
- 13:00 Write a pipeline that turns their PDF claim forms into structured data with an LLM and validation rules.
- 15:00 Security review call: explain data flows, encryption, retention and access controls.
- 16:00 Call with your company's product team: three customers need the same connector; propose building it into the product.
- 17:00 Write the weekly status update for the customer's executive sponsor.

## The skill profile

| Area | What it means for an FDE |
|---|---|
| **Engineering breadth** | Backend APIs, data pipelines, SQL, scripting, frontend enough to build internal tools, cloud and networking basics, debugging unfamiliar systems |
| **Data skills** | Cleaning, transforming and validating messy data; understanding schemas you did not design |
| **AI engineering** | Prompting, RAG, evals, tool use, agents (Books 10–11) — central for AI companies |
| **Enterprise awareness** | SSO, security reviews, compliance, change management, procurement realities |
| **Communication** | Explaining technical ideas to non-technical people; writing clearly; running meetings and demos |
| **Problem framing** | Turning vague asks ("we want AI") into concrete, valuable, feasible projects |
| **Ownership and judgment** | Acting without detailed instructions; deciding what matters; knowing when to escalate |
| **Speed with quality** | Shipping useful prototypes in days without creating unmaintainable messes |

## What makes the role attractive — and hard

| Attractive | Hard |
|---|---|
| Direct impact you can see | Context switching across customers and problems |
| Fast learning across industries and systems | Ambiguity; no clear spec |
| Mix of coding and people work | Travel or on-site time (varies by company) |
| Visibility to leadership and customers | Pressure from customer deadlines and expectations |
| Strong path to product, engineering leadership, or founding a company | Less deep ownership of one codebase over years |

## Career paths

FDE experience leads naturally to: senior/staff FDE or deployment lead; product management (you know what customers need); solutions architecture; engineering management; or founding a startup (you have seen real problems at many companies).

## What comes next

Every engagement starts by understanding the customer's real problem, which is rarely the one first described. Chapter 2 covers discovery, problem framing and scoping.

!!! summary "Chapter summary"
    - FDEs are engineers who deliver specific customer outcomes by building in the customer's real environment and feeding learnings back to the product.
    - The role overlaps with solutions engineering and consulting but involves much more production engineering.
    - Engagements go from discovery to prototype to production to measured outcome.
    - The skill profile combines engineering breadth, data and AI skills, enterprise awareness and strong communication and judgment.

!!! exercise "Exercises"
    1. Read five FDE or deployment-engineer job descriptions from different companies. Make a table of the skills they ask for and rate yourself on each.
    2. Interview someone in a customer-facing technical role about their week. What surprised you?

!!! quiz "Quiz"
    1. How does an FDE differ from a solutions engineer and from a product engineer?
    2. A customer asks for "a chatbot". What is the FDE's first job?
    3. Why is a measured business outcome a better success criterion than "delivered features"?
    4. Name three skills the role needs that typical product engineering roles exercise less.
    5. What can make the role hard to sustain, and how do strong FDEs manage it?
