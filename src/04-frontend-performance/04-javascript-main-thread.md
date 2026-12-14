# JavaScript and Main-Thread Performance

## Where we are

Chapter 3 got resources onto the device quickly. This chapter is about the cost of JavaScript after it arrives: parsing, compiling, running and hydrating, all on the main thread that must also respond to the user. It builds on the event loop (Book 01, Chapter 6) and React's rendering costs (Book 02, Chapter 10), and focuses on INP.

Ideas this chapter uses:

- **Long task**: main-thread work longer than 50 ms; input that arrives during it waits.
- **Code splitting**: dividing the bundle so routes and features load only when needed (Book 01, Chapter 5).
- **Web Worker**: a separate thread that can run JavaScript without blocking the page (Book 01, Chapter 6).

## The problem

JavaScript is the most common reason modern sites feel slow — not because of download size alone, but because every byte must be **parsed, compiled and executed** on the main thread, which also has to respond to the user. A 1 MB bundle can block a mid-range phone for several seconds.

## First principle: the cheapest JavaScript is the JavaScript you do not ship

Before optimizing code, remove it:

1. Is this feature needed on this page? → Code-split it to where it is needed.
2. Is this component interactive? → If not, render it on the server with no JS.
3. Is this library needed? → Use the platform (`Intl`, `fetch`, `<dialog>`, CSS) or a smaller library.

## Bundle analysis

Run an analyzer and look at a treemap of your bundles:

```bash
npx vite-bundle-visualizer           # Vite
ANALYZE=true npm run build           # Next.js with @next/bundle-analyzer configured
npx source-map-explorer dist/assets/*.js
```

Typical findings:

| Finding | Fix |
|---|---|
| A huge date library (moment + all locales) | `date-fns` (tree-shakeable) or `Intl` / Temporal |
| Whole `lodash` | Import specific functions or use native methods |
| Icon library imported as a whole | Import icons individually |
| Charting/editor/map libraries in the main bundle | Lazy-load where used |
| Duplicate copies of a library (two versions) | Dedupe dependencies (`npm dedupe`, align versions) |
| Polyfills for features all target browsers support | Update `browserslist` targets; differential serving |
| Big JSON/data embedded in JS | Fetch it, or move to the server |

### Tree shaking

Bundlers remove unused exports **if** the code uses ES modules and has no side effects on import. Library authors mark `"sideEffects": false` in package.json. Avoid `import * as lib` patterns and barrel files that re-export everything (`index.ts` with hundreds of exports can defeat tree shaking and slow dev servers).

## Code splitting strategies

```tsx
// Route-level (automatic in Next.js/React Router; manual otherwise)
const Settings = lazy(() => import("./routes/Settings"));

// Interaction-level: load on intent
async function openEditor() {
  const { Editor } = await import("./Editor");
  // ...
}
<button onMouseEnter={() => import("./Editor")} onClick={openEditor}>Edit</button>  // preload on hover

// Visibility-level: load when scrolled near
const Reviews = lazy(() => import("./Reviews"));   // render inside an IntersectionObserver-driven wrapper
```

Balance: too many tiny chunks = many requests and waterfalls; too few = unused code downloaded. Let the bundler group shared vendor code; split at route and heavy-feature boundaries.

## Hydration cost

On server-rendered React pages, hydration often is the largest long task during load: React must download all component code and re-run every component. Reduce it by:

- **Server Components** for non-interactive parts (no hydration needed).
- Smaller client component trees; `"use client"` at leaves.
- Suspense boundaries for **selective hydration** (parts hydrate independently; the one the user interacts with gets priority).
- Deferring non-critical islands (hydrate on visible/idle).

!!! challenge "Checkpoint: find your biggest bundle cost"
    Run a bundle analyser on a project and list the five largest modules in the initial bundle. For one of them, either lazy-load it, replace it with a smaller alternative, or remove it. You are ready to continue if you measured the before and after size of the initial JavaScript.

## Breaking up long tasks (improving INP)

When a task must do a lot of work, split it and **yield** to the main thread so the browser can handle input and paint in between:

```javascript
async function processItems(items) {
  for (let i = 0; i < items.length; i++) {
    process(items[i]);
    if (i % 50 === 0) await yieldToMain();      // give the browser a chance every 50 items
  }
}

function yieldToMain() {
  if (globalThis.scheduler?.yield) return scheduler.yield();   // keeps priority; modern Chromium
  return new Promise(resolve => setTimeout(resolve, 0));
}
```

### Make interactions respond first, then do the rest

```javascript
button.addEventListener("click", async () => {
  button.classList.add("is-loading");          // 1. immediate visual feedback (cheap)
  await yieldToMain();                         // 2. let the browser paint that feedback
  const result = heavyComputation();           // 3. then the expensive part
  render(result);
  queueMicrotask(() => sendAnalytics("click"));  // non-urgent work later (or requestIdleCallback)
});
```

In React: keep state updates for urgent feedback separate, wrap expensive ones in `startTransition`, and use `useDeferredValue` (Book 02).

### Debounce and throttle input handlers

- **Debounce** search inputs (run after typing stops).
- **Throttle** scroll/resize/pointermove work, or better, use `requestAnimationFrame`, IntersectionObserver and ResizeObserver.

## Web Workers for heavy computation

Move CPU-heavy work off the main thread entirely: parsing large CSV/JSON, image processing, encryption, search indexing (e.g., building a client-side Fuse/FlexSearch index), diffing, syntax highlighting, running WebAssembly or small ML models.

```javascript
// main.js — with Comlink to call worker functions like normal async functions
import * as Comlink from "comlink";
const worker = Comlink.wrap(new Worker(new URL("./search.worker.js", import.meta.url), { type: "module" }));
const results = await worker.search("red shoes");

// search.worker.js
import * as Comlink from "comlink";
Comlink.expose({ async search(q) { /* heavy work */ return matches; } });
```

Data passed to workers is copied (structured clone); for large binary data, **transfer** `ArrayBuffer`s instead of copying.

## Third-party script governance

Third parties often contribute most of the main-thread time on commercial sites.

1. **Inventory** every third-party script and its owner and purpose.
2. **Measure** its cost (DevTools Performance → group by domain; WebPageTest request blocking to compare).
3. **Load later**: after `load`, on idle, or on interaction.
4. **Isolate**: run in a worker (Partytown) or sandboxed iframe where possible.
5. **Facades** for chat widgets, video embeds, maps.
6. **Server-side** alternatives: server-side tagging/analytics reduce client work.
7. **Review regularly**; remove unused tags from tag managers.

## Modern JavaScript and browser targets

Ship modern syntax to modern browsers; old transpiled code (ES5 + polyfills) is larger and slower. Set `browserslist` to realistic targets (e.g., "defaults and supports es6-module" or Baseline Widely Available) based on your analytics.

## Memory and long sessions

Apps used for hours (dashboards, chats, editors) must not leak memory:

- Clean up listeners, intervals, observers, subscriptions and sockets.
- Bound caches (LRU, max sizes); drop old pages from infinite lists.
- Avoid holding detached DOM nodes in closures or global maps.
- Measure with heap snapshots and the Memory panel's allocation timeline; watch `performance.memory` trends in RUM where available.

## What comes next

Less JavaScript and shorter tasks make each visit faster. Caching makes repeat visits and repeated data fast, at every layer from the browser to the CDN. Chapter 5 covers caching.

!!! summary "Chapter summary"
    - Ship less JS first: analyze bundles, replace heavy libraries, tree-shake, avoid barrel files.
    - Split code by route, interaction and visibility; preload on intent.
    - Reduce hydration with Server Components and selective hydration.
    - Break long tasks with `scheduler.yield()`; give feedback first, defer non-urgent work.
    - Move heavy computation to Web Workers.
    - Govern third-party scripts; ship modern code; prevent memory leaks.

!!! exercise "Exercises"
    1. Analyze a project's bundle; remove or lazy-load the largest dependency; measure the difference in TBT.
    2. Write a function that sorts 200,000 items and blocks the UI. Move it into a Web Worker and verify the page stays responsive.
    3. Find a slow interaction with the DevTools INP insights and split its work with `scheduler.yield()`.

!!! quiz "Quiz"
    1. A click handler runs 300 ms of synchronous work. Rewrite the approach so the user sees feedback within one frame, without reducing total work.
    2. A chat widget adds 400 KB of JavaScript and runs on page load. What is a "facade", and how does it help?
    3. You ship modern JavaScript to all browsers instead of transpiling to ES5. Name two benefits.
    4. A SPA's memory grows from 80 MB to 900 MB after an hour of use. List three likely causes.
    5. Why can a Web Worker not directly update the DOM, and how does it return results?
