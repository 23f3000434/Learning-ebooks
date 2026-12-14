# Micro-Frontends and Large-Scale Frontend Organization

## Where we are

Chapters 1–4 designed a single frontend application. Large organisations face a different problem: 20 teams changing one codebase, waiting on one release train. Micro-frontends split the frontend so teams can build and deploy independently. This chapter explains when that is worth its real costs, how to split and compose, and the alternatives.

Ideas this chapter uses:

- **Deployment**: releasing a new version to users; independent deployment means one team can release without coordinating with others.
- **Design system**: shared tokens and components that keep a product consistent (Book 02, Chapter 7).
- **Monorepo**: one repository containing many projects, with tooling that builds and tests only what changed.

## The problem

Consider an e-commerce company with 200 frontend engineers in 20 teams: search, product page, cart, checkout, account, seller tools. With one frontend application:

- Every deploy contains everyone's changes; one team's bug blocks everyone's release.
- Builds and test suites take 40 minutes.
- Teams wait on each other for reviews in shared code.
- Upgrading React requires coordinating all 20 teams at once.

**Micro-frontends** apply the microservices idea to the frontend: split the UI into pieces that **independent teams develop, test and deploy independently**, composed into one experience for the user.

## First principle: it is an organizational solution

Micro-frontends solve **people and process** problems (team autonomy, independent releases), not technical performance problems. In fact they usually make performance, consistency and complexity **worse**. Use them when the organizational pain is greater than the technical cost.

!!! warning "Do not start with micro-frontends"
    For one team or a few teams, a well-structured **modular monolith** or **monorepo** with clear ownership and fast CI gives most of the benefits with far fewer problems. Consider micro-frontends when many teams are truly blocked by a shared deploy.

## How to split

Split **vertically by business domain**, so each team owns a slice end to end (UI + BFF + sometimes backend):

```text
           ┌──────────────────────── Shell (app container) ───────────────────────┐
           │  header / navigation / auth / design system / shared services          │
           ├───────────────┬────────────────┬───────────────┬──────────────────────┤
 Routes:   │  /search/*    │  /product/*    │  /cart,       │  /account/*          │
           │  Search team  │  Product team  │  /checkout/*  │  Account team        │
           │               │                │  Checkout team│                      │
           └───────────────┴────────────────┴───────────────┴──────────────────────┘
```

Prefer **route-level** splits (each micro-frontend owns whole pages). Splitting one page into fragments from many teams is possible (e.g., a "recommendations" widget on the product page) but harder.

!!! challenge "Checkpoint: split a real product"
    For an e-commerce site with search, product pages, cart, checkout and account, draw how you would split it between five teams: which routes each team owns, what is shared, and how the header's cart count is updated when another team's page adds an item. You are ready to continue if no two teams must deploy together for a normal feature.

## Composition techniques

| Technique | How | Pros | Cons |
|---|---|---|---|
| **Separate apps + links** (multi-page) | Each domain is its own app on its own path; navigation is a full page load | Simplest, strongest isolation | Full reloads between domains; shared shell duplicated |
| **Server-side composition** | Server/edge assembles HTML fragments from different services (SSI, ESI, edge includes, fragment frameworks) | Fast first load, SEO-friendly | Infrastructure complexity |
| **Build-time composition** | Micro-frontends published as npm packages, built into one app | Simple tooling | Not independent deploys — defeats the purpose |
| **Run-time composition via Module Federation** | Shell loads remote JS bundles at runtime (Webpack/Rspack Module Federation, Vite federation plugins) and shares dependencies like React | Independent deploys, SPA-like navigation, shared deps | Version coordination, runtime failures, complex debugging |
| **iframes** | Each piece in an iframe | Total isolation (security, styles) | Poor UX: sizing, routing, accessibility, performance |
| **Web Components** | Each micro-frontend exposes custom elements | Framework-agnostic | Shadow DOM styling, SSR limitations |

### Module Federation example (conceptual)

```javascript
// shell config
new ModuleFederationPlugin({
  name: "shell",
  remotes: {
    checkout: "checkout@https://cdn.example.com/checkout/remoteEntry.js",
  },
  shared: { react: { singleton: true, requiredVersion: "^19.0.0" },
            "react-dom": { singleton: true, requiredVersion: "^19.0.0" } },
});

// shell routes
const CheckoutApp = lazy(() => import("checkout/App"));
<Route path="/checkout/*" element={
  <ErrorBoundary fallback={<CheckoutUnavailable />}>
    <Suspense fallback={<PageSkeleton />}><CheckoutApp /></Suspense>
  </ErrorBoundary>} />
```

## Hard problems and their solutions

| Problem | Solution |
|---|---|
| **Inconsistent UI** | Shared **design system** package with tokens; visual review; lint rules |
| **Duplicate dependencies** (three copies of React) | Shared singletons in federation; agreed version ranges; platform team owns upgrades |
| **Communication between micro-frontends** | Keep it minimal. Use the **URL**, browser **custom events** (`window.dispatchEvent(new CustomEvent("cart:updated"))`), or a tiny shared event bus. **Never** share a global store across teams |
| **Shared state (user, cart count)** | Shell provides a small, versioned API (current user, auth token access, navigation); domains own their data via their own BFFs |
| **Routing** | Shell owns top-level routes; each micro-frontend owns its sub-routes |
| **CSS conflicts** | CSS Modules / scoped styles / prefixes; no global styles except the design system's reset and tokens |
| **Performance** | Performance budgets per micro-frontend; shared vendor chunks; monitor total JS; prefer server composition for first load |
| **Failure isolation** | Error boundary and fallback around each remote; timeouts on remote loading |
| **Testing** | Each team tests its piece; contract tests for shell APIs; E2E smoke tests for integrated critical journeys |
| **Version skew** | Remotes must stay backward compatible with the shell's API; versioned remote manifests; ability to pin or roll back a remote |

## The platform team

Successful micro-frontend organizations have a **platform (or "frontend infrastructure") team** that owns: the shell, design system, build tooling and templates, shared observability, performance budgets, and upgrade paths. Product teams then focus on their domains.

## Alternatives that scale well without micro-frontends

- **Monorepo + modular monolith** with code ownership (`CODEOWNERS`), enforced module boundaries, and **affected-only** builds/tests (Nx, Turborepo) — fast CI even with hundreds of engineers.
- **Trunk-based development + feature flags** — teams merge daily and release independently via flags rather than via separate deploys.
- **Multiple apps by audience** (customer web, seller portal, admin) — natural boundaries without runtime composition.

## What comes next

You now have the full design toolkit. The remaining chapters apply it to classic case studies, starting with a component that looks simple but touches almost every concern: autocomplete. Chapter 6 designs it end to end.

!!! summary "Chapter summary"
    - Micro-frontends solve team autonomy and independent deployment at large organizational scale.
    - Split vertically by business domain, preferably by route.
    - Compose via separate apps, server-side composition, Module Federation, Web Components or iframes — each with trade-offs.
    - Solve consistency with a shared design system; keep cross-app communication minimal (URL, events).
    - A platform team is essential. Many organizations are better served by a modular monorepo.

!!! quiz "Quiz"
    1. A company with one 6-person frontend team wants micro-frontends "for scalability". What do you recommend and why?
    2. Two micro-frontends bundle different versions of React. Name two problems this causes.
    3. Compare iframes and Module Federation as composition methods on isolation and performance.
    4. Why should micro-frontends communicate through the URL and events rather than sharing a global store?
    5. What does a platform team provide in a micro-frontend organisation?
