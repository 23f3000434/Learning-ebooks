# From Idea to Plan

## Where we are

Books 00–11 taught technologies: frontend, backend, system design, performance, DevOps, security, AI and agents. Knowing them does not guarantee that a project succeeds; most projects fail from building the wrong thing, unmaintainable code, risky releases or neglected operations. This book covers the practices that make any project succeed, from the first idea to operating it. It starts with turning an idea into a small, clear plan.

How this book is built:

- Chapter 1: from idea to plan (problem, user stories, MVP, design doc).
- Chapter 2: code quality and structure.
- Chapter 3: Git workflow, pull requests and code review.
- Chapter 4: a practical testing strategy.
- Chapter 5: configuration, releases and operations.
- Chapter 6: product quality, team habits and checklists.

Ideas this chapter uses:

- **Requirements**: functional (what it does) and non-functional (how well), as in system design (Book 03, Chapter 1; Book 06, Chapter 1).
- **Iteration**: releasing a small version, learning from users, then improving.
- **Trade-off**: choosing one benefit at the cost of another, written down so the reasoning survives.

## The problem

Most failed projects do not fail because of bad code. They fail because the team built the wrong thing, built too much, or never finished. Students start with "I'll build an Uber clone with microservices and Kubernetes" and stop after the login page. Companies spend six months on features nobody uses. Good engineers spend a little time up front to understand the problem, cut the scope and plan the work.

## First principle: build the smallest thing that solves a real problem for a specific user, then iterate

## Step 1: Understand the problem

Before writing code, answer in writing:

| Question | Example (college club event app) |
|---|---|
| **Who** is the user? | Club coordinators and students at one college |
| **What problem** do they have today? | Events announced on 5 WhatsApp groups; registrations in Google Forms; no attendance record |
| **How** do they solve it now? | Manual forms, spreadsheets, reminders by hand |
| **What does success look like?** | Coordinators create an event in 2 minutes; students register in 2 taps; attendance taken by QR code |
| **What is out of scope?** | Payments, multiple colleges, chat |

Talk to two or three real users if you can. Watching someone do the task today reveals requirements nobody writes down.

## Step 2: Write user stories and acceptance criteria

```text
As a club coordinator, I want to create an event with title, date, venue and capacity,
so that students can register.

Acceptance criteria:
- Required: title, start time, venue; capacity optional (unlimited if blank)
- Start time cannot be in the past
- Event appears on the public events page immediately
- Only coordinators of that club can edit or delete it
```

Acceptance criteria become your test cases.

!!! challenge "Checkpoint: user stories with acceptance criteria"
    Write five user stories for a project you want to build, each with testable acceptance criteria ("Given ..., when ..., then ..."). You are ready to continue if another person could decide from each criterion alone whether the story is done.

## Step 3: Cut to an MVP

List every feature, then sort with **MoSCoW**:

| Must have | Should have | Could have | Won't have (now) |
|---|---|---|---|
| Create events, register, list events, login | QR attendance, email reminders | Calendar export, event images | Payments, chat, mobile app |

The **minimum viable product** is only the "Must" column. Ship it, get feedback, then add the next most valuable thing. A project that is live with three features beats an unfinished one with twenty.

## Step 4: Write a short design document

For anything taking more than a few days, write a one- to three-page design doc. Writing forces clear thinking and lets others catch problems before they are coded.

```markdown
# Design: Campus Events MVP

## Context and goals
Problem, users, success metrics (from Step 1).

## Non-goals
Payments, multi-college support, native apps.

## Proposed solution
- Next.js app (App Router) + PostgreSQL (Neon) + Drizzle ORM; deployed on Vercel.
- Auth: college Google accounts via OAuth; role table for coordinators.
- Data model: users, clubs, club_members(role), events, registrations(unique user+event).
- Pages: /events, /events/[id], /clubs/[slug]/manage.
- Capacity enforced in a transaction (SELECT ... FOR UPDATE on the event row).

## Alternatives considered
- Google Forms + Sheets automation: cheap, but no attendance or access control.
- Separate React SPA + Express API: more moving parts for a 2-person team.

## Risks and open questions
- Do all students have college Google accounts? (ask the admin office)
- Peak load when a popular event opens: ~800 registrations in 5 minutes — fine for one Postgres.

## Milestones
1. Auth + events CRUD (week 1)  2. Registration with capacity (week 2)
3. QR attendance (week 3)       4. Polish, accessibility, launch (week 4)
```

Larger decisions get recorded as **Architecture Decision Records (ADRs)**: a short file per decision with context, decision, and consequences, so future team members know *why* things are the way they are.

```markdown
# ADR 004: Use PostgreSQL row locks for event capacity
Status: accepted (2026-03-02)
Context: Two students may register for the last seat at the same time.
Decision: Lock the event row in the registration transaction and count registrations.
Consequences: Simple and correct at our scale; revisit if registration traffic exceeds ~100/s per event.
```

## Step 5: Choose technology deliberately

| Principle | Meaning |
|---|---|
| **Boring technology** | Prefer proven tools you (and the team) know. Spend "innovation tokens" only where they matter |
| **Fit the problem and team** | A two-person team does not need microservices, Kubernetes or event sourcing |
| **Managed services early** | Managed database, auth and hosting let you focus on the product |
| **Avoid lock-in where it is cheap to avoid** | Standard SQL, standard protocols, your own domain |
| **Consider operations** | Who will patch, back up, monitor and pay for it? |

A sensible default stack for most web projects in 2026: TypeScript, React with Next.js (or a Vite SPA), a Node backend (Hono, Fastify or Next route handlers) or Python FastAPI, PostgreSQL, Redis only when needed, object storage for files, a managed host, GitHub Actions for CI. Change any of these for a concrete reason.

## Step 6: Break work into tasks and estimate

- Split milestones into tasks of **half a day to two days**. If you cannot estimate a task, it needs more investigation (a time-boxed "spike").
- Build a **walking skeleton** first: the thinnest end-to-end slice (a page that reads one row from the database, deployed to production with CI). Then add features to a working system.
- Estimate in ranges, track actuals, and learn your multiplier. Most people underestimate by 1.5–3×; integration, testing, edge cases and deployment take longer than the "happy path".
- Plan in short cycles (one or two weeks): pick the top items, finish them, demo, reflect, repeat.

## Common mistakes

| Mistake | Better |
|---|---|
| Starting with architecture diagrams for imaginary scale | Design for 10× your realistic load, not 10,000× |
| Building login, settings and admin before the core feature | Build the core value first |
| No written plan ("it's all in my head") | One-page design doc and task list |
| Big-bang launch after months of work | Ship a walking skeleton in week one, then iterate |
| Choosing tools to put on a CV | Choose tools that fit; learn new ones in a focused side project |

## What comes next

A good plan gets the right thing built. Chapter 2 makes sure it is built in a way that the next person (including you in six months) can understand and change: naming, functions, modules, errors, types, dependencies and refactoring.

!!! summary "Chapter summary"
    - Define user, problem, current workaround, success and non-goals before coding.
    - Write user stories with acceptance criteria; they become tests.
    - Cut to an MVP with MoSCoW; ship, then iterate.
    - Write a short design doc; record big decisions as ADRs.
    - Choose boring, well-fitting technology and managed services.
    - Build a walking skeleton first; split work into small, estimable tasks; plan in short cycles.

!!! exercise "Exercises"
    1. Pick a real problem around you. Write the Step 1 table, five user stories with acceptance criteria, and a MoSCoW list.
    2. Write a two-page design doc for its MVP and ask a friend to find three weaknesses.
    3. Build and deploy the walking skeleton in a single day.

!!! quiz "Quiz"
    1. A founder wants "an app like Uber for laundry" with 25 features in v1. Describe how you would cut it to an MVP.
    2. What belongs in a short design document, and why write it before coding?
    3. What is a non-goal, and why is it useful to list them?
    4. Why choose "boring technology" for a new project, and when is a new technology justified?
    5. What is a "walking skeleton", and what risk does it reduce?
