# React and Next.js

## Where we are

Chapter 2 covered the language. This chapter covers React (rendering and reconciliation, state, effects, hooks, performance) and Next.js (Server Components, rendering modes, caching and Server Actions). The source chapters are Book 02, Chapters 1–7.

Ideas this chapter uses:

- **Re-render**: React calling a component function again after its state, props or context change (Book 02, Chapter 2).
- **Effect**: code that synchronises a component with an external system after rendering (Book 02, Chapter 3).
- **Server Component**: a component that runs only on the server and sends rendered output, not its JavaScript, to the browser (Book 02, Chapter 6).

## React fundamentals

### Q1. What problem does React solve? [J]

Keeping the UI in sync with changing state. Instead of manually updating the DOM after every change, you describe what the UI should look like for a given state (`UI = f(state)`), and React works out the minimal DOM updates. Components make UIs composable and reusable.

### Q2. What happens when state changes in React? [J/M]

Calling a state setter schedules a re-render of that component (React batches multiple updates). React calls the component function again to get a new element tree, **reconciles** it with the previous tree to find differences, and commits the minimal changes to the DOM. Children re-render by default when a parent re-renders. Effects run after the commit.

### Q3. Why do lists need `key`s, and why is the array index a bad key? [J]

Keys tell React which item is which between renders, so it can preserve component state and DOM nodes when items are added, removed or reordered. Using the index breaks when the order changes: React reuses the wrong component instance, so input values or state appear on the wrong row. Use stable unique IDs from the data.

### Q4. Controlled vs uncontrolled inputs? [J]

A controlled input's value comes from React state and updates via `onChange` — React is the source of truth, useful for instant validation and dependent fields. An uncontrolled input keeps its value in the DOM; you read it on submit (`FormData`, refs). Uncontrolled forms with form actions and libraries like React Hook Form reduce re-renders for large forms.

### Q5. Explain `useEffect`, its dependency array and cleanup. [J/M]

`useEffect` synchronizes a component with something outside React (subscriptions, timers, DOM APIs, non-React widgets). It runs after render when its dependencies change; the returned cleanup runs before the next effect run and on unmount. In development Strict Mode, effects run twice on mount to reveal missing cleanups. Common mistakes: fetching data in effects without handling races or caching (use a data library or server components), and using effects to compute derived state (just compute it during render).

### Q6. What are the rules of hooks, and why do they exist? [J]

Call hooks only at the top level of components or custom hooks — not in conditions, loops or nested functions. React identifies each hook's state by its call order on every render; conditional calls would shift the order and mix up state.

### Q7. When do you use `useMemo`, `useCallback` and `React.memo`? Does the React Compiler change this? [M]

`useMemo` caches an expensive computed value; `useCallback` caches a function identity; `React.memo` skips re-rendering a component when its props are shallowly equal. Use them when profiling shows a real cost or when stable identities are needed (dependencies of effects, memoized children). The **React Compiler** automatically memoizes components and values at build time, removing most manual memoization in projects that enable it; you still need to write pure components that follow the rules of React.

### Q8. How do you share state between components? [J/M]

Lift state to the nearest common parent and pass props; use context for values many components need (theme, current user) — remembering every consumer re-renders when the value changes; use a store (Zustand, Redux Toolkit, Jotai) for complex client state; use a server-state library (TanStack Query) or server components for data from APIs; and keep shareable UI state in the URL (filters, tabs, pagination).

### Q9. Server state vs client state? [M]

Server state lives on the server and is cached on the client: it can be stale, shared by users, and needs fetching, caching, deduplication, background refresh and invalidation — tools like TanStack Query handle this. Client state is owned by the browser session: form input, open menus, selected tab. Mixing them in one global store causes stale data and complexity.

### Q10. What are error boundaries? [M]

Components that catch rendering errors in their subtree and show a fallback UI instead of crashing the whole app. They do not catch errors in event handlers or async code (handle those with try/catch and state). In Next.js, `error.tsx` files create route-level error boundaries.

### Q11. What are Suspense and transitions? [M/S]

`<Suspense>` shows a fallback while children are waiting (lazy-loaded code, data in frameworks that support it, server components streaming). `startTransition` / `useTransition` mark state updates as non-urgent so urgent updates (typing) stay responsive while React prepares the new UI in the background; `useDeferredValue` defers re-rendering expensive parts with a lagging value.

### Q12. What changed in React 19? [M]

Actions (async functions in transitions, with pending state handled for you) and form integration (`<form action={fn}>`), `useActionState`, `useFormStatus`, `useOptimistic` for optimistic UI, the `use` API to read promises and context, refs as regular props (no `forwardRef` needed), document metadata tags rendered from components, stable Server Components and Server Actions (Server Functions), and better hydration error messages. The React Compiler is a separate, opt-in build tool.

### Q13. How would you optimize a slow React page? [M/S]

Measure first with the React Profiler and the Performance panel. Then: avoid unnecessary re-renders (state colocated close to where it is used, split contexts, memoization or the compiler); virtualize long lists (TanStack Virtual); lazy-load heavy components and routes; move work to the server (server components) to ship less JavaScript; defer non-urgent updates with transitions; debounce expensive handlers; and optimize images and fonts. Confirm improvements with metrics (INP, LCP).

!!! challenge "Checkpoint: explain a re-render"
    Build a small component tree where typing in an input re-renders an expensive sibling list. Use the React DevTools Profiler to show the re-render, then fix it in two ways (move state down, and `memo`). You are ready to continue if you can explain why each fix works and which you would prefer.

## Next.js and rendering

### Q14. Compare CSR, SSR, SSG and ISR. [M]

| | How | Good for | Cost |
|---|---|---|---|
| **CSR** | Browser downloads JS and renders | Highly interactive apps behind login | Slow first load, weak SEO |
| **SSR** | Server renders HTML per request | Personalized or fresh pages with SEO | Server work per request, TTFB |
| **SSG** | HTML generated at build | Docs, marketing, blogs | Rebuild to update |
| **ISR** | Static pages regenerated after a time or on demand | Catalogs, content that changes sometimes | Slight staleness |

Modern frameworks mix them per route, and streaming SSR sends HTML progressively.

### Q15. What are React Server Components? [M/S]

Components that run only on the server (at build or request time). They can read databases and secrets directly, and send rendered output to the client without their code — reducing JavaScript shipped. Client Components (`"use client"`) are needed for state, effects, event handlers and browser APIs. Server components can render client components and pass serializable props; client components cannot import server components, but can receive them as `children`.

### Q16. What are Server Actions (Server Functions)? [M]

Async functions marked `"use server"` that run on the server but can be called from client code or used directly as form actions. They simplify mutations (no hand-written API route), work with progressive enhancement, and integrate with revalidation. They are public HTTP endpoints under the hood, so **authenticate, authorize and validate input in every action**.

### Q17. What is hydration, and what causes hydration errors? [M]

Hydration attaches React's event handlers and state to server-rendered HTML so it becomes interactive. Errors happen when the client's first render differs from the server HTML: using `Date.now()`, `Math.random()`, `window` or locale-dependent formatting during render, invalid HTML nesting, or browser extensions modifying the DOM. Fix by rendering deterministic content and moving browser-only logic into effects or client-only components.

### Q18. Explain caching in the Next.js App Router at a high level. [S]

Next.js can cache at several levels: fetched data and computed results on the server, rendered route output (static vs dynamic rendering), and the client-side router cache of visited segments. Recent versions make caching explicit and opt-in (for example the `"use cache"` directive with cache lifetimes and tags) and dynamic rendering the default for request-specific data. You invalidate with tag- or path-based revalidation after mutations. Interviewers want to hear that you know what is cached where, how long, and how it is invalidated — and that caching rules have changed between major versions, so you check the docs for the version you use.

### Q19. How do you handle authentication in a Next.js app? [M]

Use a proven library or provider (Auth.js, Clerk, Better Auth, or your backend's sessions). Store sessions in HttpOnly, Secure, SameSite cookies. Check authentication in middleware/proxy for redirects, **and** check authorization again in server components, route handlers and server actions close to the data — middleware alone is not sufficient protection.

### Q20. How do you test React applications? [M]

Unit and integration tests with Vitest/Jest and Testing Library, querying by role and label like a user (`getByRole("button", { name: "Save" })`) and asserting visible results; mock the network with MSW rather than mocking internals; Playwright for end-to-end flows; Storybook for visual states; and accessibility checks with axe. Avoid testing implementation details such as internal state or component structure.


## What comes next

Chapter 4 covers what happens under the framework: how browsers render, how to measure and improve performance, frontend security and real-time data.

!!! quiz "Quiz"
    1. Why should list items not use the array index as `key` when the list can be reordered?
    2. A `useEffect` fetches data with `[]` dependencies and an object prop is used inside. What bug appears, and how do you fix it?
    3. Explain when to use `useMemo` and when it is wasted effort.
    4. A Next.js page shows stale data after a mutation. Name two ways to make it fresh.
    5. What cannot be done in a Server Component, and how do you add interactivity?
