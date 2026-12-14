# Rendering Strategy and Application Architecture

## Where we are

Chapter 1 introduced the RADIO framework and why requirements come first. This chapter covers the "Architecture" step: choosing how each route renders (Book 02, Chapter 6, explained the strategies), reducing hydration cost, using the edge, and structuring application code so many engineers can work on it safely.

Ideas this chapter uses:

- **Hydration**: running JavaScript on the client to make server HTML interactive (Book 00, Chapter 7; Book 02, Chapter 6).
- **CDN edge**: servers in many cities that serve cached content near users (Book 00, Chapter 4).
- **Feature flag**: a runtime switch that turns code paths on or off for chosen users without a new deploy.

## The problem

Every route in your app must answer: **where and when is the HTML produced, and how much JavaScript does the browser need?** The answer drives first-load speed, SEO, server cost, complexity and how fresh the data is. Getting this right per route is one of the most important frontend architecture decisions.

## First principle: move work to where it is cheapest and closest

- Work done **at build time** is done once and served from a CDN to everyone: cheapest and fastest — but data can be stale.
- Work done **on the server per request** is fresh and personalized, close to the data, on powerful machines — but costs server time on every request.
- Work done **in the browser** costs nothing for you but runs on the user's device, which may be slow, and requires downloading JS first.

## Choosing per route

| Route type | Examples | Recommended | Why |
|---|---|---|---|
| Marketing / docs / blog | Home, pricing, articles | **SSG** (or ISR) | Same for everyone; SEO; served from CDN |
| Catalog / listing pages | Product pages, category pages | **ISR / cached SSR** with on-demand revalidation; personalized bits streamed or client-fetched | SEO + scale; data changes occasionally |
| Search results | `/search?q=...` | **SSR** (streamed), cache popular queries at the edge | Infinite combinations; SEO for some |
| Personalized feed / dashboard | Home feed, inbox, account | **SSR shell + streaming** or **CSR** behind login | No SEO need; highly dynamic |
| Highly interactive tools | Editors, canvas, spreadsheets | **CSR** (SPA-like) inside a server-rendered shell | Mostly client logic; long sessions |
| Checkout | Cart, payment | **SSR** for first view; client interactivity; never cache | Correctness, security, speed |

Modern frameworks let you **mix** these per route, and even within a page (static shell + dynamic streamed holes = Partial Prerendering).

## The cost of hydration and how to reduce it

With classic SSR, the browser must download JS for **every** component on the page and re-run it to hydrate — even for parts that are never interactive. Strategies to reduce this:

1. **Server Components**: non-interactive parts ship no JS.
2. **Islands** (Astro): only interactive islands hydrate.
3. **Lazy/progressive hydration**: hydrate below-the-fold or rarely used parts on visibility or interaction.
4. **Selective hydration** (React 18+): Suspense boundaries hydrate independently, and React prioritizes the part the user interacts with first.
5. **Resumability** (Qwik): no hydration at all.

## Edge rendering

**Edge runtimes** (Cloudflare Workers, Vercel/Netlify edge functions) run code in data centers near the user. Good for: redirects, A/B test bucketing, geolocation-based content, auth checks, lightweight personalization. Caution: if the page needs data from a database in one region, rendering at the edge far from the database can be **slower** (many round trips across the world). Render near your data, or cache data at the edge.

!!! challenge "Checkpoint: a per-route rendering table"
    For an online learning platform, list eight routes (home, course catalogue, course detail, lesson player, quiz, profile, admin, checkout) and choose a rendering strategy and cache policy for each, with one sentence of justification. You are ready to continue if no route uses SSR only out of habit and every choice is tied to freshness, personalisation or SEO.

## Application architecture patterns

### Monolithic frontend (one app, one deploy)

One codebase, one build, one deploy. Simplest. Scales well to dozens of engineers with good **internal modularity** (feature folders, lint-enforced boundaries, ownership files). **This should be your default.**

### Monorepo with packages

One repository with multiple apps and shared packages (`ui`, `utils`, `api-client`, `config`), managed with pnpm workspaces + Turborepo/Nx. Apps can deploy independently while sharing code with atomic changes across packages.

```text
repo/
├── apps/
│   ├── web/          (Next.js customer site)
│   ├── admin/        (Vite SPA)
│   └── mobile/       (Expo)
└── packages/
    ├── ui/           (design system)
    ├── api-client/   (typed API calls + Zod schemas)
    └── config/       (eslint, tsconfig)
```

### Micro-frontends

Split the frontend into **independently developed and deployed** applications, owned by different teams, composed at runtime into one experience. Covered in depth in the micro-frontends chapter. Use only when organizational scale demands it; the costs are significant.

### Backend for Frontend (BFF)

A thin server layer, owned by the frontend team, between the browser and backend services:

```text
Browser ──► BFF (Next.js server / Node) ──► user-service
                                         ──► catalog-service
                                         ──► recommendations-service
```

Benefits: one request per screen instead of many; payloads shaped for the UI; secrets stay on the server; auth via secure cookies; protocol translation (gRPC/internal → JSON). Next.js Server Components and Server Functions effectively make the framework server a BFF. Mobile and web may have separate BFFs because they need different data shapes.

## Layered client architecture

Inside the app, separate concerns into layers with one-way dependencies:

```text
  Routes / pages          (composition, data loading per route)
        │
  Features                (cart, checkout, search: UI + logic for one domain)
        │
  Shared UI               (design system components: no business logic)
        │
  Domain & data layer     (API client, schemas, caching, domain functions: pure, testable)
        │
  Platform                (fetch wrapper, logging, analytics, feature flags, i18n)
```

Rules: lower layers never import from higher ones; features do not import each other's internals. Enforce with lint rules (`eslint-plugin-boundaries`, Nx module boundaries) rather than hope.

## Routing design

- **URL is the source of truth** for navigational state; every meaningful screen has a URL.
- **Nested routes and layouts** keep shells (sidebar, header) mounted while content changes.
- **Route-level code splitting** so each route loads only its code.
- **Data loading at the route level** starts fetches in parallel with code loading (no waterfalls).
- **Prefetch** likely next routes on hover/viewport.
- **Guarding**: redirect unauthenticated users on the server (middleware) — client-side checks are only for UX.

## Feature flags and gradual rollout

Large frontends ship behind **feature flags**: code is deployed but enabled for 1% → 10% → 100% of users, by segment, with instant rollback without redeploy. Also used for A/B experiments. Evaluate flags on the server where possible to avoid flicker (showing old UI, then switching). Remove flags after rollout — stale flags become technical debt.

## What comes next

Rendering decides where HTML comes from. Most pages also need data: which API style to use, how to paginate, cache, write safely, update in real time and survive bad networks. Chapter 3 covers data and client–server communication.

!!! summary "Chapter summary"
    - Choose rendering per route: SSG for static, ISR/cached SSR for catalogs, SSR/streaming for dynamic, CSR for tools behind login.
    - Reduce hydration cost with Server Components, islands, selective/lazy hydration.
    - Edge rendering helps only if data is also near the edge.
    - Default to a modular monolith or monorepo; micro-frontends only for organizational scale.
    - Use a BFF to shape data for screens and keep secrets server-side.
    - Layered architecture with enforced boundaries; URL as navigation truth; feature flags for safe rollout.

!!! quiz "Quiz"
    1. Rendering at the edge moved HTML generation to a city near the user, but pages got slower. The database is in one region. Explain why.
    2. A product catalogue has 2 million pages and prices change a few times a day. Why is SSG at build time a bad fit, and what would you use?
    3. Name two techniques that reduce hydration cost and say what each avoids.
    4. Why do most teams benefit from a modular monolith or monorepo before micro-frontends?
    5. How do feature flags make deployments safer? Give one risk they introduce.
