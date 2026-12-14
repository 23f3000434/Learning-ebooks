# The Big Picture: How Software Systems Are Built, and Who Builds Them

## Where we are

Chapter 7 followed one request from browser to server and back. This chapter zooms out from that single request to the whole system that answers it: the frontend, the backend, the database and the supporting services, how they are arranged, and which engineering roles own each part. The rest of the library follows this map.

Ideas this chapter uses:

- **Client and server**: the client sends requests (the browser or a mobile app); the server answers them (Chapter 6).
- **Database**: a program that stores data permanently and answers questions about it (books 05 and 21 go deep).
- **Deploy**: copying a new version of your code onto the machines that serve users.

## Client and server

Almost every system you will build follows the **client–server** model:

- A **client** asks for things: a browser, a mobile app, a CLI tool, another server.
- A **server** answers: it holds the data and the rules.

Why not put everything in the client? Because:

1. **Trust.** The client is on the user's device. The user can change anything there. Prices, permissions and balances must be decided on the server.
2. **Shared data.** Your messages must be visible to your friend's phone. Shared data needs a shared place.
3. **Power and secrets.** Servers hold database passwords, API keys, and big compute (AI models).

!!! danger "Golden rule"
    **Never trust the client.** Anything sent from a browser or app can be faked. Always validate and authorize on the server.

## The parts of a typical web application

```text
                 +----------------------------------+
   Users  ---->  |  Frontend (runs in the browser)  |  HTML, CSS, JS/TS, React...
                 +----------------+-----------------+
                                  |  HTTPS (JSON, HTML)
                 +----------------v-----------------+
                 |  Backend / API server            |  Node, Python, Go, Java...
                 |  - business logic                |
                 |  - authentication/authorization  |
                 +----+-----------+-----------+-----+
                      |           |           |
              +-------v--+  +-----v----+  +---v-----------------+
              | Database |  |  Cache   |  | Other services:     |
              | Postgres |  |  Redis   |  | queue, file storage |
              +----------+  +----------+  | email, payments, AI |
                                          +---------------------+
```

### Frontend

Everything that runs on the user's device and that they see and touch. Responsible for: layout, interaction, accessibility, speed of the user experience, talking to APIs, and handling loading and error states.

### Backend

Everything that runs on servers. Responsible for: the API, business rules ("a user can only cancel an order within 24 hours"), authentication, storing and querying data, talking to other services, background jobs, and scaling.

### Database

Where data lives permanently. **Relational** (PostgreSQL, MySQL) store data in tables with strict structure and support powerful queries and transactions. **Non-relational/NoSQL** (MongoDB, DynamoDB, Cassandra, Redis) trade some of that for flexibility or scale. Book 05 covers both from scratch.

### Infrastructure

The machines, networks and services everything runs on: servers, containers, load balancers, CDNs, DNS, cloud accounts, CI/CD pipelines, monitoring.

## Common architecture shapes (preview)

You will learn these deeply in Book 06. For now, know the names:

| Shape | Idea | Good for |
|---|---|---|
| **Monolith** | One application, one codebase, one deploy | Almost all new projects and small teams |
| **Modular monolith** | One deploy, but strict internal modules | Growing teams that want order without the cost of microservices |
| **Microservices** | Many small services, each deployed separately | Large organizations with many teams |
| **Serverless** | Functions run on demand by the cloud (AWS Lambda) | Spiky traffic, event processing, small teams |
| **Event-driven** | Services communicate by publishing events to queues/streams | Decoupling, async workflows |

!!! tip "Start with a monolith"
    Almost every successful company started with a monolith. Microservices solve **organizational** problems (many teams stepping on each other) more than technical ones. Do not start there.

!!! challenge "Checkpoint: draw a real system"
    Pick an app you use daily (food delivery, payments, chat). Draw boxes for its client apps, backend services, databases, caches, queues and third-party services (maps, payments, SMS), with arrows for requests. You are ready to continue if every arrow in your drawing is labelled with what data travels on it and who trusts whom.

## The engineering roles (2026)

Job titles vary between companies, but the core roles are:

### Frontend Engineer

Builds the user interface. Deep knowledge of HTML, CSS, JavaScript/TypeScript, a framework (usually React), browser internals, performance, accessibility, and design systems. Senior frontend engineers do **frontend system design**: how a large app is structured, how data flows, how it stays fast.

### Backend Engineer

Builds APIs, services and data systems. Deep knowledge of one or two languages (Go, Java, Python, Node/TypeScript, C#, Rust), databases, caching, queues, concurrency, API design, and **backend system design** (scaling, reliability).

### Full-Stack Engineer

Comfortable across frontend and backend, usually with one side stronger. Common in startups. Often owns a feature end to end: database table → API → UI.

### DevOps / Platform / Site Reliability Engineer (SRE)

Builds and runs the platform: CI/CD, containers, Kubernetes, cloud infrastructure as code, monitoring, on-call, incident response. SREs focus on reliability using measurable targets (SLOs).

### Security Engineer

Finds and fixes vulnerabilities, designs secure systems, handles identity, secrets, compliance, and incident response.

### Data Engineer / ML Engineer

Data engineers build pipelines that move and transform data. ML engineers train, deploy, and monitor machine learning models.

### AI Engineer

A newer role (grew fast from 2023 onward). Builds products on top of large language models (LLMs): prompting, retrieval-augmented generation (RAG), tool use, agents, evaluations, cost and latency optimization. Usually a strong software engineer who learned AI, not a researcher. Books 10 and 11.

### Forward Deployed Engineer (FDE)

An engineer who works **directly with customers**, inside or alongside their teams, to make a product succeed in their real environment. The role was made famous by Palantir, and since 2024–2025 AI companies (including the major model labs) and many startups hire FDEs heavily to deploy AI systems inside enterprises.

An FDE does: discovery (understand the customer's actual problem), rapid prototyping, integrating with messy customer data and systems, deploying in their cloud or on-premise, building custom workflows and agents, training users, and feeding lessons back to the product team. They need full-stack skills, deployment skills, AI skills, and excellent communication. Book 14 is entirely about this role.

### Engineering levels

Most companies use levels roughly like:

| Level | Typical expectation |
|---|---|
| Intern / Junior (L1–L2) | Completes well-defined tasks with guidance |
| Mid (L3) | Completes features independently |
| Senior (L4–L5) | Designs systems, leads projects, mentors, handles ambiguity |
| Staff / Principal (L6+) | Sets technical direction across teams, solves organization-wide problems |

The jump to senior is mostly about **judgment, ownership, communication and design** — not about knowing more syntax.

## Environments

Software moves through environments:

- **Local / development**: your laptop.
- **CI** (continuous integration): automated tests run on every change.
- **Staging / preview**: a copy of production for testing with realistic data.
- **Production (prod)**: the real system real users use.

!!! warning "Never test in production by accident"
    Keep separate databases, API keys and configuration for each environment. Many disasters start with "I thought I was connected to staging."

## What comes next

You now have the map of a web system. To work on any part of it you need everyday tools: a terminal to control machines, Git to track code, and an editor and debugger. Chapters 9–11 teach these, starting with the terminal and Linux, which run almost every server.

!!! summary "Chapter summary"
    - Client asks, server answers; never trust the client.
    - A web app = frontend + backend + database + other services + infrastructure.
    - Start with a monolith; learn other architectures later.
    - Roles: frontend, backend, full-stack, DevOps/SRE, security, data/ML, AI engineer, forward deployed engineer.
    - Environments: local → CI → staging → production.

!!! exercise "Exercises"
    1. Pick an app you use (e.g., a food delivery app). Draw its client, backend services, and databases as you imagine them.
    2. List 5 rules that must be enforced on the server in that app, not in the client.
    3. Which role from this chapter excites you most? Write why, and which books in this library matter most for it.

!!! quiz "Quiz"
    1. A checkout request from the browser includes `"total": 499`. What must the server do with that number, and why?
    2. A startup has 4 engineers and no customers yet. Should it build 12 microservices or a monolith? Give two concrete costs of the wrong choice.
    3. A bug never appears in staging but always appears in production. List three differences between the environments that could cause it.
    4. Where should the secret API key for a payment provider live: in the frontend code or the backend? What happens if it is put in the frontend?
    5. Which role would most likely own: (a) the on-call rotation and SLOs, (b) building a custom integration on-site with a large customer, (c) the design system's components?
