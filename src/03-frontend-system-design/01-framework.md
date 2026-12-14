# What Frontend System Design Is, and a Framework for It

## Where we are

Book 02 taught you to build React and Next.js applications: components, server data, forms, state, rendering, accessibility, tests and performance. Each of those was a decision about one feature. Frontend system design is making all of those decisions together, up front, for a whole product, and explaining the trade-offs. This chapter gives a framework (RADIO) that the rest of the book applies.

How this book is built:

- Chapter 1: the RADIO framework.
- Chapters 2–4: the main design areas (rendering and architecture; data and APIs; performance, accessibility, i18n, security and observability).
- Chapter 5: organising frontends for many teams (micro-frontends).
- Chapters 6–9: case studies that apply everything (autocomplete, news feed, chat and collaborative docs, e-commerce).

Ideas this chapter uses:

- **Rendering strategies**: CSR, SSR, SSG, ISR and streaming decide when and where HTML is produced (Book 02, Chapter 6).
- **Server state vs client state**: data owned by a server must be cached and refreshed; UI state lives in the browser (Book 02, Chapters 3 and 5).
- **Non-functional requirement**: a quality the system must have (fast, accessible, works offline, secure), as opposed to a feature it must provide.

## The problem

"Design the Facebook news feed." "Design an autocomplete." "Design Google Docs." In a frontend system design interview (and in real senior work), you get a vague product and must turn it into a clear architecture: what runs where, how data flows, how it stays fast, correct, accessible and secure — and what trade-offs you chose and why.

Without a framework, people jump straight into component code, forget huge areas (offline, accessibility, error states), and run out of time. With a framework, you cover the important ground every time.

## First principle: frontend system design is about the client as a system

Backend system design asks: how do servers, databases and queues handle millions of users? **Frontend system design** asks: how does **one client application**, running on unreliable networks and devices you do not control, deliver a fast, correct and pleasant experience — and how do **many engineers** build it without stepping on each other?

The client is a real distributed system node: it caches data, handles failures, synchronizes with servers, and manages its own state machine. Treat it that way.

## The RADIO framework

A widely used structure (with variations) is **RADIO**:

| Step | Question | Output | Time (45-min interview) |
|---|---|---|---|
| **R**equirements | What are we building, for whom, under what constraints? | Functional + non-functional requirements, scope | ~5–8 min |
| **A**rchitecture | What are the major pieces and how do they talk? | Component/module diagram, rendering strategy | ~8–10 min |
| **D**ata model | What data exists on the client, where does it live? | Entities, client stores, normalized cache | ~5–8 min |
| **I**nterface (API) | How does the client talk to servers, and components to each other? | Endpoints/payloads, pagination, real-time protocol, component props | ~8–10 min |
| **O**ptimizations & deep dives | How do we make it fast, robust, accessible, secure? | Performance, offline, a11y, i18n, security, observability | ~10–15 min |

## Step 1: Requirements

Never start designing before clarifying. Ask about:

### Functional requirements (what it does)

- Core user actions (the 3–5 most important). Everything else is out of scope unless asked.
- Who are the users? Anonymous visitors, logged-in users, admins?
- Which platforms? Desktop web, mobile web, native apps?

### Non-functional requirements (how well it does it)

| Area | Questions |
|---|---|
| **Performance** | Target devices and networks? (A ₹10,000 Android phone on 4G in India is very different from a MacBook on fiber.) LCP/INP targets? |
| **Scale** | How many items in a list (10 or 10 million)? How many concurrent users editing? Update frequency? |
| **Availability / offline** | Must it work offline or on flaky networks? |
| **SEO** | Must pages be indexed? Social previews? |
| **Accessibility** | WCAG 2.2 AA (default answer: yes, always) |
| **Internationalization** | Languages, right-to-left scripts, currencies, time zones? |
| **Security / privacy** | Sensitive data? Payments? User-generated content (XSS)? |
| **Real-time** | Do users need updates instantly? |
| **Team** | One team or many? Independent deployments needed? |

!!! tip "State your assumptions out loud"
    If the interviewer says "you decide", decide explicitly: "I'll assume 50M daily users, mostly mobile web, global, SEO matters for public pages, and real-time updates within a few seconds are enough." This shows judgment and gives you a fixed target.

## Step 2: Architecture

Draw the big boxes:

```text
┌──────────────────────────────── Client ─────────────────────────────────┐
│  ┌────────────┐   ┌─────────────────┐   ┌───────────────────────────┐   │
│  │  UI layer  │◄──│ State / stores  │◄──│ Data layer (API client,   │   │
│  │ (components│   │ (UI, URL, server│   │ cache, real-time, offline │   │
│  │  & routes) │──►│  cache)         │──►│ queue, service worker)    │   │
│  └────────────┘   └─────────────────┘   └─────────────┬─────────────┘   │
└───────────────────────────────────────────────────────┼─────────────────┘
                                                        │ HTTP / WS / SSE
                         ┌──────────────┐     ┌─────────▼─────────┐
                         │ CDN (static, │     │ BFF / API gateway │──► services
                         │ images, SSR) │     └───────────────────┘
                         └──────────────┘
```

Decide and justify:

- **Rendering strategy** per route (CSR, SSR, SSG/ISR, streaming) — next chapter.
- **Component hierarchy** for the main screen.
- **Where data is fetched** (server components/loaders vs client queries).
- **Real-time channel** if needed (polling, SSE, WebSocket).
- **BFF** (Backend for Frontend): a server layer owned by the frontend team that aggregates backend services into exactly the data each screen needs.

!!! challenge "Checkpoint: requirements for a real product"
    Pick a product (for example a ride-booking web app). Write five functional requirements, five non-functional requirements with numbers (for example "search results in under 300 ms at p75 on mid-range phones"), and three assumptions you would confirm with an interviewer. You are ready to continue if every non-functional requirement is measurable.

## Step 3: Data model

List the **entities** the client handles and their key fields, and decide **where each piece of state lives** (Book 02's classification):

```text
Post   { id, authorId, text, media[], createdAt, likeCount, likedByMe, commentCount }
User   { id, name, avatarUrl }
Feed   { postIds[], nextCursor }

Server state:  posts, users, feed pages  → normalized client cache
URL state:     selected tab, open post id
UI state:      composer text (draft, persisted), menu open
```

**Normalization**: store each entity once by ID and reference it by ID elsewhere. If a user changes their avatar, you update one record instead of every post that embeds the user. GraphQL clients (Apollo, Relay) normalize automatically; with REST you can normalize manually or design payloads to avoid deep duplication.

## Step 4: Interface (API)

Define the **client–server contract** for the core actions:

```text
GET  /api/feed?cursor=abc&limit=20
  → { items: Post[], users: Record<id, User>, nextCursor: "def" | null }

POST /api/posts            { text, mediaIds[] }   Idempotency-Key: <uuid>
  → 201 { post: Post }

POST /api/posts/:id/like   → 200 { likeCount, likedByMe }
WS   /realtime  events: post.created, post.liked, comment.created
```

Talk about: REST vs GraphQL, pagination style (cursor), payload shape (only what the screen needs), error format, idempotency for writes, and real-time protocol. Also define important **component interfaces** (props of the reusable components), especially for component-design questions like "design an autocomplete".

## Step 5: Optimizations and deep dives

Pick the deep dives that matter for **this** product, not a generic list:

- **Performance**: initial load (code splitting, SSR, critical CSS, image strategy), runtime (virtualization, memoization), network (caching, prefetching, compression).
- **Reliability**: error boundaries, retries with backoff, optimistic updates with rollback, offline support.
- **Accessibility**: keyboard navigation, focus management, ARIA live regions, reduced motion.
- **Internationalization**: translation loading, RTL, formatting.
- **Security**: XSS (sanitization of user content), CSRF, CSP, auth token handling.
- **Observability**: real-user monitoring, error tracking, analytics.

## How you are evaluated

Interviewers (and real design reviewers) look for:

1. **Clarifying ambiguity** instead of assuming silently.
2. **Breadth** — you covered the important dimensions.
3. **Depth** — you went deep where it matters (e.g., the virtualization strategy for a feed).
4. **Trade-offs** — "I chose X over Y because…, at the cost of…". There is no single right answer.
5. **User focus** — loading, empty, error states; slow networks; accessibility.
6. **Communication** — clear diagrams, structured thinking, checking in with the interviewer.

!!! warning "Common failure modes"
    Starting to code immediately. Designing the backend in detail instead of the client. Ignoring error/empty/loading states. Ignoring accessibility. Listing buzzwords ("I'll use Redux, GraphQL, micro-frontends") without reasons.

## What comes next

With requirements clear, the first big design decision is how pages are rendered and how the application is structured: per-route rendering, hydration cost, edge rendering and architecture patterns. Chapter 2 covers these.

!!! summary "Chapter summary"
    - Frontend system design treats the client as a real system on unreliable networks and devices.
    - RADIO: Requirements → Architecture → Data model → Interface → Optimizations.
    - Clarify functional and non-functional requirements; state assumptions.
    - Decide rendering strategy, data flow, state placement, API contract, real-time channel.
    - Deep-dive where the product needs it; always explain trade-offs.

!!! quiz "Quiz"
    1. In an interview you are asked to "design Instagram's web feed" and you start drawing components immediately. What have you skipped, and what can go wrong?
    2. Give an example of a requirement that changes the rendering strategy, and one that changes the real-time channel.
    3. Why is a normalized client data model (entities by ID) useful for a feed where the same user appears in many posts?
    4. What is a BFF (backend for frontend), and name two problems it solves for a frontend team?
    5. List four things interviewers evaluate besides "the final diagram".
