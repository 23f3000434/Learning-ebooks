# Your Roadmap: Beginner to Advanced (2026)

## Where we are

You have finished the technical foundations: how computers, data, networks, DNS and HTTP work, and the tools and algorithms you will use every day. This last chapter of Book 00 turns the library into a plan: which books to read in which order, what to build at each stage, and how to show employers what you can do.

Ideas this chapter uses:

- **Stage**: a block of weeks focused on one set of books plus projects that apply them.
- **Portfolio**: deployed projects with source code and write-ups that prove your skills.
- **Part I and Part II**: Books 00–15C teach you to build and ship products; Books 16–32 teach the computer science underneath them in depth.

## The shape of the journey

```text
Stage 0  Foundations            (this book)                         2–4 weeks
Stage 1  Frontend basics        (Book 01)  + small projects          6–8 weeks
Stage 2  Backend basics         (Book 05)  + full-stack project      6–8 weeks
Stage 3  Modern frameworks      (Book 02)  + testing + deploy        6–8 weeks
Stage 4  Deployment & security  (Books 08, 09)                       4–6 weeks
Stage 5  System design & perf   (Books 03, 04, 06, 07)               8–12 weeks
Stage 6  AI engineering & agents (Books 10, 11)                      6–8 weeks
Stage 7  Production projects    (Book 13, projects 7–10)             ongoing
Stage 8  Specialize: FE / BE / Full-stack / FDE (Book 14)            ongoing
Stage 9  Interview preparation  (Books 15A–C)                        4–8 weeks
Stage 10 CS depth (Part II)      (Books 16–32)                        12–24 months, alongside work
```

Best practices (Book 12) are read alongside everything.

## Stage-by-stage checklists

Use these as "can I do this without help?" checklists.

### Stage 0 — Foundations

- [ ] Explain CPU, RAM, disk, network and the latency table.
- [ ] Explain IP, port, TCP vs UDP, DNS lookup, HTTP request/response, HTTPS.
- [ ] Answer "what happens when you type a URL" in detail.
- [ ] Use the terminal comfortably (navigate, files, pipes, grep, permissions, SSH).
- [ ] Use Git: commit, branch, merge, resolve conflicts, push, PR.
- [ ] Know Big-O and the core data structures.

### Stage 1 — Frontend basics

- [ ] Semantic HTML and accessible forms.
- [ ] CSS box model, Flexbox, Grid, responsive design.
- [ ] JavaScript: types, functions, closures, objects, arrays, `this`, promises, async/await, event loop, modules.
- [ ] DOM manipulation and events.
- [ ] Fetch data from an API and show it.
- [ ] TypeScript basics.
- **Projects:** portfolio site, a to-do app in plain JS, a weather app using a public API.

### Stage 2 — Backend basics

- [ ] Build a REST API with Node/TypeScript (Express/Fastify/Hono) or Python (FastAPI).
- [ ] SQL: tables, keys, joins, indexes, transactions. Use PostgreSQL.
- [ ] Authentication (sessions or tokens) and password hashing.
- [ ] Validation, error handling, logging.
- [ ] Write tests for your API.
- **Project:** full-stack notes app with login.

### Stage 3 — Modern frontend

- [ ] React: components, props, state, effects, hooks, forms, lists, context.
- [ ] Next.js (or React Router / TanStack Start): routing, server rendering, server components, data fetching.
- [ ] Server-state libraries (TanStack Query), basic client state.
- [ ] Testing (Vitest, Testing Library, Playwright).
- [ ] Accessibility checks and Lighthouse.
- **Project:** a blog or e-commerce front end with real backend.

### Stage 4 — Deployment and security

- [ ] Deploy to a VPS: Linux user, SSH keys, firewall, Nginx/Caddy, HTTPS, systemd or Docker.
- [ ] Docker and Docker Compose.
- [ ] CI/CD with GitHub Actions.
- [ ] Deploy on AWS (EC2/ECS/Lambda, RDS, S3, CloudFront).
- [ ] OWASP Top 10, secrets management, secure headers, rate limiting.
- **Project:** deploy your full-stack app twice: once on a VPS, once on AWS.

### Stage 5 — System design and performance

- [ ] Frontend system design: rendering strategies, state architecture, caching, performance budgets.
- [ ] Backend system design: load balancing, caching, replication, sharding, queues, consistency.
- [ ] Do 10 case studies on paper (URL shortener, chat, feed, etc.).
- [ ] Core Web Vitals; profiling in DevTools.
- [ ] Database query optimization (EXPLAIN), load testing.

### Stage 6 — AI engineering and agents

- [ ] Call LLM APIs; prompting; structured output; streaming.
- [ ] Embeddings and vector search; build RAG.
- [ ] Evaluations (evals); cost and latency control; guardrails.
- [ ] Tool use, agent loops, MCP servers, multi-step workflows.
- **Projects:** "chat with your documents" app; an agent that completes a real multi-step task.

### Stage 7 — Production projects

- [ ] A multi-tenant SaaS app with auth, billing, background jobs, emails, monitoring.
- [ ] Infrastructure as code (Terraform), containers at scale (ECS or Kubernetes).
- [ ] Observability: logs, metrics, traces, alerts, dashboards.

### Stage 8 — Specialize

Pick a direction based on what you enjoy most:

- **Frontend**: design systems, performance, accessibility, complex state, animation, frontend architecture.
- **Backend**: distributed systems, databases internals, high-scale APIs, Go/Java/Rust.
- **Full-stack**: product engineering, shipping fast end to end.
- **Forward Deployed Engineer**: customer-facing engineering, integrations, AI deployment, communication (Book 14).
- **AI Engineer**: agents, evals, retrieval, model serving.

### Stage 9 — Interviews

- [ ] ~150 DSA problems by pattern.
- [ ] 15+ system design mock interviews (frontend or backend as relevant).
- [ ] Behavioral stories (STAR format) ready for common questions.
- [ ] Role-specific question banks (Books 15A–C).

### Stage 10 — Computer-science depth (Part II)

Part II is what separates engineers who can use systems from engineers who can build, debug and scale them. Read it alongside a job or after Stage 7, in three tracks that can run in parallel:

- **Machine track** (Books 16, 17, 18, 23, 24): explain where every cycle and byte goes; read `perf` and flame graphs; debug with `strace`, `gdb` and sanitizers; write correct concurrent code; write C and Rust without undefined behaviour.
- **Data and distribution track** (Books 19, 21, 22, 28, 32): explain TCP, TLS and QUIC at the packet level; explain B-trees, LSM trees, MVCC and query plans; reason about consensus, replication and partial failure; build batch and streaming pipelines; operate Kubernetes and define SLOs.
- **Theory and design track** (Books 20, 25, 26, 27, 29, 30, 31): solve algorithm problems by deriving the approach; build a small interpreter and compiler; tune the JVM; design maintainable architectures and usable interfaces; use probability, linear algebra and optimization; train and evaluate models.

Checklist:

- [ ] Profile a slow program down to cache misses or lock contention and fix it (Books 16, 23).
- [ ] Trace a request from the browser through DNS, TCP, TLS, the kernel, the server and the database, naming every queue it waits in (Books 17, 19, 21).
- [ ] Implement a key-value store with a write-ahead log, crash recovery and replication (Books 21, 22, 24).
- [ ] Write a lexer, parser and bytecode VM for a small language (Book 25).
- [ ] Run a service on Kubernetes with SLOs, burn-rate alerts and a chaos experiment (Book 32).

!!! challenge "Checkpoint: make your plan"
    Write your plan for the next 12 weeks in your `book-00.md` file: which stage you are in, which books and chapters each week, and one small project per stage. You are ready to continue if every week has both a reading goal and a building goal, and the total hours fit your real calendar.

## A suggested weekly rhythm

| Day | Focus |
|---|---|
| Mon–Thu | 1–2 hours reading/learning + 1–2 hours building |
| Fri | Build only (apply the week's learning to a project) |
| Sat | Bigger project session; deploy something |
| Sun | Review notes, spaced repetition, light reading; rest |

## Building a portfolio that gets interviews

Hiring managers look for evidence that you can **ship real things**:

1. **3–5 strong projects**, deployed and live, with clean READMEs (what it is, screenshots, architecture diagram, how to run, what you learned, trade-offs).
2. **Real users or real data**, even if small (a tool for your college club beats a 20th to-do app).
3. **Depth** in at least one project: tests, CI/CD, monitoring, security, performance numbers.
4. **Writing**: a blog post explaining a hard bug you solved or a system you designed.
5. **Open-source contributions**: even documentation fixes show you can work in someone else's codebase.

## Staying current

Technology changes fast — especially AI tools. The fundamentals in this library (networks, HTTP, databases, caching, consistency, security principles, rendering, testing) change slowly. Tools change quickly. Learn fundamentals deeply and tools as needed.

Good habits:

- Read release notes of the tools you use (React, Node, Next.js, PostgreSQL, your cloud).
- Follow official engineering blogs of companies that operate at scale.
- Rebuild one old project every year with current tools; you will see what really changed.

## What comes next

Book 00 is complete. You understand what happens underneath every web application. Book 01 starts building on top of it: HTML, CSS, JavaScript and TypeScript, the languages of the browser that renders the pages you followed in Chapter 7.

!!! summary "Final words for Book 00"
    You now understand what happens underneath every web application: the machine, the data, the network, DNS, HTTP, the browser, the terminal and Git. Everything in the rest of this library stands on these foundations. When something confuses you later, come back here: the answer is very often in the latency table, the HTTP chapter, or the URL journey.

    Next: **Book 01 — Frontend Foundations.**

    When you have built and shipped real projects, continue to Part II (Books 16–32) for the computer-science depth behind them.

!!! quiz "Quiz"
    1. Using the stage durations, what is the shortest and longest time to finish Stages 0–2? How many hours is that at 15 hours a week, using the shortest time?
    2. Why does the roadmap put Book 05 (backend basics) before Book 02 (modern frontend frameworks) in Stages 2–3, even though the books are numbered the other way?
    3. Which Part II track contains Book 23 (Concurrency), and which earlier books does it depend on?
    4. Name four things that make a portfolio project convincing to a hiring manager, according to this chapter.
    5. You have 6 months before interviews and already know HTML, CSS and JavaScript. Which stages would you prioritise, and which books would you skip for now? Justify with the roadmap.
