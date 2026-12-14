# The Framework Landscape and Choosing Your Stack

## Where we are

Chapters 1–10 covered React and Next.js in depth. React is one answer to the question from Chapter 1: how does a framework know what to update when state changes? Other frameworks answer it differently (signals, compilation), and rendering architectures (islands, resumability, hypermedia) trade JavaScript cost against flexibility. This chapter compares them so you can choose deliberately.

Ideas this chapter uses:

- **Virtual DOM diffing**: React re-renders components and compares the output to find DOM changes (Chapter 1).
- **Hydration cost**: downloading and running JavaScript to make server HTML interactive (Chapter 6).
- **Signal**: a reactive value that knows exactly which computations and DOM nodes depend on it, so changing it updates only those.

## Why look beyond React?

React is the safest default for jobs and ecosystem, but it is not the only good choice, and the ideas move between frameworks. Knowing the landscape helps you choose well, read other codebases, and answer "why React?" in interviews with real arguments instead of habit.

## First principle: how does a framework know what to update?

Every UI framework must answer one question: **when state changes, which parts of the screen must change?** There are three main answers.

| Approach | How it works | Frameworks |
|---|---|---|
| **Re-render and diff (virtual DOM)** | Re-run component functions, compare new and old element trees, patch differences | React, Preact |
| **Fine-grained reactivity (signals)** | Each piece of state knows exactly which DOM nodes and computations depend on it; only those update. Components run once. | Solid, Vue (refs, with a VDOM for templates), Svelte 5 (runes), Angular (signals), Preact Signals |
| **Compile-time** | A compiler turns components into direct DOM update instructions | Svelte, Solid (JSX compiled), Vue Vapor mode |

**Signals** have become the industry trend: Angular, Vue, Svelte, Solid and Qwik all use them, and there is a TC39 proposal to add signals to JavaScript itself. React chose a different path: keep the simple "re-render" model and make it fast with the **React Compiler** and concurrent rendering.

```javascript
// The signal idea in a few lines
const count = signal(0);
const double = computed(() => count.value * 2);    // tracks count automatically
effect(() => console.log(double.value));           // re-runs only when double changes
count.value = 5;                                    // logs 10
```

## The major frameworks (2026)

| Framework | Character | Meta-framework | Choose when |
|---|---|---|---|
| **React** | Library; huge ecosystem; JSX; Server Components | Next.js, React Router, TanStack Start | Default for most teams; most jobs; React Native for mobile |
| **Vue** | Approachable; single-file components; signals-based reactivity | Nuxt | Teams wanting gentle learning curve and batteries included; popular in Asia and Europe |
| **Angular** | Full framework (routing, forms, DI, HTTP) by Google; TypeScript-first; signals | built-in (SSR) | Large enterprises wanting one opinionated standard |
| **Svelte** | Compiler; very little runtime; concise | SvelteKit | Small bundles, delightful DX, smaller teams |
| **Solid** | React-like JSX with signals; very fast | SolidStart | Performance-critical UIs, React developers wanting signals |
| **Qwik** | Resumability: no hydration; loads JS only on interaction | Qwik City | Content sites needing instant interactivity |
| **Astro** | Content-first; ships zero JS by default; "islands" of any framework | itself | Blogs, docs, marketing sites |
| **htmx / Hotwire** | Server returns HTML fragments; minimal JS | with any backend (Django, Rails, Go) | Server-rendered apps with modest interactivity |

!!! challenge "Checkpoint: same component, two frameworks"
    Build the same counter-with-list component in React and in one signals-based framework (Solid, Svelte 5 or Vue). You are ready to continue if you can explain, for each, what code re-runs when the counter changes.

## Rendering architectures compared

| Architecture | Idea | JS cost |
|---|---|---|
| **SPA** | Browser renders everything | High |
| **SSR + hydration** | Server renders HTML; client re-runs everything to attach interactivity | High |
| **Islands** (Astro) | Static HTML page with independent interactive islands hydrated separately | Low |
| **Server Components** (React) | Non-interactive components never ship JS; client components hydrate | Medium–low |
| **Resumability** (Qwik) | Server serializes state; client resumes without re-executing | Very low |
| **Hypermedia** (htmx) | Server sends HTML fragments in response to interactions | Very low |

## Mobile and desktop with web skills

- **React Native** (with **Expo**): real native iOS/Android apps written in React. Its New Architecture (Fabric, TurboModules, JSI) is now the default. Expo Router brings file-based routing. Book 11 covers mobile in depth.
- **Flutter** (Dart) and native **Swift/Kotlin** are the main alternatives.
- **Capacitor/Ionic**: wrap a web app in a native shell.
- **Electron** and **Tauri** (Rust, smaller and lighter): desktop apps with web technology.

## Choosing a stack: a decision guide

Ask these questions in order:

1. **What does the team already know well?** Familiarity beats theoretical advantages for delivery speed.
2. **Does it need SEO or fast first load for anonymous users?** → Server rendering (Next.js, Nuxt, SvelteKit, Astro).
3. **Is it a logged-in app (dashboard, admin, internal tool)?** → An SPA (Vite + React + TanStack Router/Query) is simple and cheap; server rendering is optional.
4. **Is it mostly content?** → Astro or a static site generator.
5. **Do we need mobile apps too?** → React + React Native lets you share knowledge, types and some logic.
6. **What is the hiring market?** React has the largest pool.
7. **Hosting constraints?** Static SPAs host anywhere (a CDN); server-rendered apps need a Node (or edge) runtime.

A sensible default for a new product in 2026:

```text
Web:      Next.js (App Router) + TypeScript + Tailwind + shadcn/ui (Radix)
Data:     Server Components + Server Functions; TanStack Query for interactive client data
Forms:    React Hook Form or form actions + Zod
State:    URL state (nuqs) + Zustand where needed
Testing:  Vitest + Testing Library + MSW + Playwright
Quality:  ESLint + Prettier (or Biome), React Compiler, strict TypeScript
Mobile:   Expo (React Native)
```

## Keeping up without drowning

The frontend world changes fast, but the **fundamentals in Books 00–02 change slowly**: HTTP, the DOM, the event loop, rendering, state, accessibility, and performance. A practical habit:

- Learn **one stack deeply**; skim others for ideas.
- Read release notes for the tools you use (React, Next.js, TypeScript).
- Follow a few good sources: official blogs, MDN, web.dev, "This Week in React", "Frontend Focus".
- Ignore hype until something solves a problem you actually have.

## What comes next

Book 02 is complete. You can build, test and optimise modern React and Next.js applications. The next step is designing large frontend systems: how to plan components, data flow, performance and reliability for complex products. Book 03 covers frontend system design.

!!! summary "Chapter summary"
    - Frameworks differ mainly in how they find what to update: re-render+diff, signals, or compile-time.
    - Signals are the trend; React relies on its compiler and concurrent rendering instead.
    - Rendering architectures trade JS cost against flexibility: SPA, SSR, islands, RSC, resumability, hypermedia.
    - Choose by team knowledge, SEO needs, app type, mobile plans and hiring market.
    - Fundamentals outlast frameworks; learn one stack deeply.

!!! exercise "Exercises"
    1. Build the same counter + filtered list in React and in Svelte or Solid. Compare code size and bundle size.
    2. Write a 1-page "stack decision record" for a hypothetical product (a food delivery app), justifying each choice.

!!! summary "Book 02 summary"
    You can now build production React applications: you understand rendering and reconciliation, state and hooks, server state with TanStack Query, Suspense and error boundaries, accessible forms with validation and actions, state architecture, Next.js with Server Components and Server Functions, styling and design systems, accessibility to WCAG 2.2 AA, testing, and React performance. Next: **Book 03 — Frontend System Design.**

!!! quiz "Quiz"
    1. In React, a counter in a parent changes. What re-runs? In Solid or Svelte 5, what re-runs?
    2. A documentation site has mostly static content and a few interactive widgets. Which rendering architecture fits best, and why?
    3. A team of 6 knows React well and must build a complex dashboard in 3 months. A new framework benchmarks 30% faster. What should they choose, and what evidence would change your answer?
    4. What does "resumability" (Qwik) avoid that hydration requires?
    5. Your company needs a web app plus iOS and Android apps with shared logic. Name two options and one trade-off of each.
