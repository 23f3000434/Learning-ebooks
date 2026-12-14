# How to Use the Projects

## Where we are

Books 00–12 taught technologies and practices. Skills become real only when you build and ship complete projects that real people use. This book gives twelve projects, ordered from beginner to production scale, each pointing to the chapters it applies. This first chapter explains how to work through them so that each one becomes portfolio evidence.

How this book is built:

- Chapter 1: the method and rules for every project.
- Chapter 2: beginner projects 1–3 (portfolio, task manager, dashboard).
- Chapter 3: intermediate projects 4–6 (full-stack apps with auth and payments).
- Chapters 4–5: production projects 7–10 (real-time, high scale, SaaS, platform).
- Chapter 6: AI projects 11–12 (RAG and a tool-using agent).

Ideas this chapter uses:

- **MVP and walking skeleton**: build the smallest end-to-end version first (Book 12, Chapter 1).
- **Definition of done**: tests, deployment, README and measurements, not only working code (Book 12, Chapter 6).
- **Portfolio evidence**: a deployed project with a clear write-up that shows decisions and trade-offs (Book 00, Chapter 13).

## The problem

Reading teaches you concepts; building teaches you engineering. Most learners get stuck between tutorials (where someone else makes every decision) and "build anything you want" (where the blank page is paralyzing). The projects in this book sit in between: each one has a clear goal, scope and guidance on the hard parts, but you make the decisions and write the code.

## First principle: finish and ship — a deployed, documented project with real users beats ten half-built ones

## The twelve projects

| # | Project | Level | Main books | Time (part-time) |
|---|---|---|---|---|
| 1 | Accessible portfolio site | Beginner | 00, 01 | 1 week |
| 2 | Task manager in plain JavaScript | Beginner | 01 | 1–2 weeks |
| 3 | Weather and air-quality dashboard | Beginner | 01 | 1 week |
| 4 | Full-stack notes app with authentication | Intermediate | 02, 05 | 2–3 weeks |
| 5 | Campus events platform | Intermediate | 02, 05, 12 | 3–4 weeks |
| 6 | E-commerce store with payments | Intermediate | 02, 03, 05, 09 | 4 weeks |
| 7 | Real-time chat with presence | Production | 03, 06, 08 | 3–4 weeks |
| 8 | URL shortener at scale with analytics | Production | 06, 07, 08 | 3 weeks |
| 9 | Multi-tenant SaaS with billing | Production | 05–09, 12 | 6–8 weeks |
| 10 | Production platform capstone on AWS | Production | 07, 08, 09 | 4–6 weeks |
| 11 | Chat with your documents (RAG) | AI | 10 | 3 weeks |
| 12 | A tool-using agent that does real work | AI | 10, 11 | 3–4 weeks |

You do not need to build all twelve. A strong portfolio has three to five projects with depth: for example 2, 5, 9 and 11, or 4, 6, 8 and 12. Pick based on the role you want (Book 00, Chapter 13).

## How each project is described

- **Goal** — what you are building and why it is a good learning project.
- **You will learn** — the concepts it exercises.
- **Scope** — MVP features and stretch features.
- **Architecture and data model** — a suggested design (you may choose differently; write down why).
- **The hard parts** — guidance and code for the trickiest pieces.
- **Milestones** — a suggested order of work.
- **Definition of done** — tests, deployment and documentation required.
- **Extensions** — ideas to go further.
- **Talking points** — what to discuss in interviews.

## The working method (for every project)

1. **Plan** (Book 12, Chapter 1): write the problem, users, MVP scope and a one-page design doc. Put them in `docs/`.
2. **Set up the repository** with formatter, linter, type checking, tests and CI from the first commit.
3. **Walking skeleton**: one page reading one row from the database, deployed with CI/CD, in the first days.
4. **Build feature by feature**: small PRs (even when working alone), each with tests.
5. **Harden**: error states, accessibility, security baseline, performance budget, observability.
6. **Document and present**: README, screenshots, architecture diagram, demo video, what you learned.
7. **Get real users**: friends, classmates, a club, a small business. Real usage reveals real problems.

!!! challenge "Checkpoint: choose and scope"
    Choose the project that matches your current level, write its README skeleton (purpose, features, architecture diagram placeholder, how to run, decisions) and a two-week plan with a walking skeleton at the end of day 2. You are ready to continue if the plan has a deployed URL as an early milestone, not the last one.

## Rules that make projects valuable

- **Use AI assistants as collaborators, not authors.** Write the core logic yourself first or at least understand and be able to rebuild every line. You will be asked about it in interviews.
- **Make your own decisions and write them down.** "I chose cursor pagination because offsets skip rows when new messages arrive" is exactly what interviewers want to hear.
- **Measure.** Lighthouse scores, p95 latency, load test results, test coverage of business logic, eval scores. Numbers make projects credible.
- **Keep it running.** A dead demo link hurts more than no link. Use free tiers carefully, set billing alerts, and add an uptime check.

## README template

```markdown
# Campus Events

Event registration and QR attendance for college clubs. Live: https://events.example.dev
Used by 4 clubs and ~600 students at <College> in the 2026 spring semester.

![screenshot](docs/screenshot.png)

## Features
- Create events with capacity; students register in two taps; waitlist
- QR code check-in with offline support; attendance export to CSV

## Architecture
![architecture](docs/architecture.png)
Next.js (App Router) on Vercel · PostgreSQL (Neon) with Drizzle · Auth.js with Google ·
Background jobs with Inngest · Sentry · GitHub Actions CI

## Key decisions
- Capacity enforced with a row lock in a transaction (see docs/adr/004).
- QR codes are signed tokens, so check-in works offline and cannot be forged.

## Running locally
pnpm install && docker compose up -d && pnpm db:migrate && pnpm dev

## Testing
pnpm test (unit + integration, Postgres in Docker) · pnpm e2e (Playwright)

## What I learned / what I'd do differently
...
```

## Presenting projects in interviews

Prepare a two-minute story for each project:

1. **Problem and users** (one sentence).
2. **What you built** and the architecture.
3. **The hardest technical problem** and how you solved it (with trade-offs considered).
4. **Results**: users, performance numbers, what broke in production and how you fixed it.
5. **What you would do differently** or next.

## What comes next

Chapter 2 starts with three beginner projects that apply Books 00–01: an accessible portfolio site, a task manager in plain JavaScript and a weather dashboard.

!!! summary "Chapter summary"
    - Twelve projects from beginner to production and AI; build three to five with depth.
    - Every project follows the same method: plan, set up, walking skeleton, features in small PRs, harden, document, real users.
    - Make and record decisions, measure results, keep demos running, and be able to explain every line.

!!! exercise "Exercises"
    1. Choose the three to five projects that fit your target role and put them on a calendar using the time estimates.
    2. Create a template repository with your standard setup (Book 12, Chapter 6) to start each project quickly.

!!! quiz "Quiz"
    1. Why is one deployed, documented project with real users more valuable than five unfinished ones?
    2. What should a project README contain to impress a hiring manager?
    3. You are stuck on a bug for 3 hours. Using the working method, what should you do next?
    4. Why deploy on day 2 instead of at the end?
    5. How do you measure and present a project's quality with numbers?
