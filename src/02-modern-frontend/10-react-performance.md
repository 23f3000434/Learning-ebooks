# React Performance: Measure, Then Fix

## Where we are

Chapter 9 made sure the app works correctly. This chapter makes sure it is fast. Book 01, Chapter 6 showed that the main thread can only do one thing at a time; in React apps it is usually busy running too much JavaScript, re-rendering too many components or managing too large a DOM. The rule is to measure first, then fix the biggest cost.

Ideas this chapter uses:

- **Re-render**: React calling a component function again (Chapters 1–2); it costs time even when the DOM does not change.
- **Bundle**: the JavaScript files the browser must download, parse and run (Book 01, Chapter 10).
- **Long task**: main-thread work longer than 50 ms, during which the page cannot respond to input.

## First principle: measure before optimizing

Most React apps are slow for a few specific reasons, not because "React is slow". Guessing leads to `useMemo` everywhere and no real improvement. The process is always:

1. **Measure** with real tools on realistic devices (a mid-range phone, throttled CPU).
2. **Find the biggest cost.**
3. **Fix that one thing.**
4. **Measure again.**

Book 04 covers whole-page performance (Core Web Vitals, network, caching). This chapter covers what is specific to React.

## Where React apps lose time

| Cost | Symptom | Typical cause |
|---|---|---|
| **Too much JavaScript** | Slow first load, slow hydration | Huge bundles, heavy libraries, everything marked `"use client"` |
| **Unnecessary re-renders** | Typing lags, clicks feel slow (bad INP) | State too high in the tree, context with frequently changing values, new object/function props each render |
| **Expensive renders** | One component takes 50+ ms | Sorting/filtering big arrays during render, rendering thousands of rows |
| **Data waterfalls** | Spinners in sequence | Fetching in nested effects |
| **Layout thrashing / heavy DOM** | Janky scroll | Thousands of DOM nodes, measuring in loops |

## Tools

- **React DevTools Profiler**: record an interaction; see which components rendered, how long each took, and **why** ("props changed", "hooks changed", "parent rendered"). Turn on "Highlight updates when components render".
- **Chrome DevTools Performance panel**: long tasks, scripting vs rendering time, INP for each interaction.
- **Bundle analyzers**: `vite-bundle-visualizer`, `@next/bundle-analyzer` — see what fills your JS.
- **React Scan**: overlays components that re-render unnecessarily.

## Fix 1: Ship less JavaScript

- Keep components as **Server Components** by default; push `"use client"` to the leaves.
- **Code-split** by route (frameworks do this automatically) and lazy-load heavy, rarely used parts (rich text editors, charts, maps, modals):

```tsx
const ChartPanel = lazy(() => import("./ChartPanel"));
{showChart && <Suspense fallback={<ChartSkeleton />}><ChartPanel data={data} /></Suspense>}
```

- **Audit dependencies**: replace `moment` (large) with `date-fns` or `Intl`; import lodash functions individually or use native methods; check sizes on bundlephobia.com / pkg-size.dev before adding packages.
- Load third-party scripts (chat widgets, analytics) after the page is interactive.

!!! challenge "Checkpoint: profile before fixing"
    Open the React DevTools Profiler on any React app, record typing into a search box, and identify the three components with the longest render time and the reason each re-rendered. You are ready to continue if you can name one change that would remove the most expensive re-render, and you have not yet added any `memo`.

## Fix 2: Avoid unnecessary re-renders

### Move state down

If typing in a search box re-renders the whole page, the search state is too high:

```tsx
// Before: every keystroke re-renders <ExpensiveDashboard />
function Page() {
  const [query, setQuery] = useState("");
  return <>
    <input value={query} onChange={e => setQuery(e.target.value)} />
    <ExpensiveDashboard />
  </>;
}

// After: state lives in a small component; the dashboard no longer re-renders
function Page() {
  return <>
    <SearchBox />
    <ExpensiveDashboard />
  </>;
}
```

### Lift content up (pass children)

Elements passed as `children` were created by the parent, so they do not re-render when the wrapper's state changes:

```tsx
function ScrollTracker({ children }: { children: React.ReactNode }) {
  const [y, setY] = useState(0);
  // ... updates y on scroll
  return <div data-y={y}>{children}</div>;   // children do NOT re-render on scroll
}
<ScrollTracker><ExpensiveContent /></ScrollTracker>
```

### Split contexts and use selectors

A context holding `{ user, theme, cart }` re-renders every consumer when anything changes. Split into separate contexts, or use a store (Zustand) where components subscribe to a **slice** with a selector.

### Memoization: React Compiler first

The **React Compiler** (a build plugin) analyzes your components and automatically memoizes values, callbacks and JSX where safe. With it enabled, most manual `useMemo`, `useCallback` and `React.memo` become unnecessary. It requires your code to follow the Rules of React (pure render, no mutation of props/state) — which is another reason to follow them.

Without the compiler, memoize manually **only where profiling shows a problem**:

```tsx
const ProductRow = memo(function ProductRow({ product, onSelect }: Props) { /* ... */ });

function ProductTable({ products }: { products: Product[] }) {
  const [selected, setSelected] = useState<string | null>(null);
  const sorted = useMemo(() => products.toSorted(byPrice), [products]);   // expensive work cached
  const handleSelect = useCallback((id: string) => setSelected(id), []);  // stable function identity
  return sorted.map(p => <ProductRow key={p.id} product={p} onSelect={handleSelect} />);
}
```

`memo` only helps if **all props are stable**. Passing a new inline object (`style={{...}}`) or function each render defeats it.

## Fix 3: Keep interactions responsive with transitions

Some updates are urgent (typing must show immediately); others can wait (filtering a 10,000-row list). Mark the slow one as a **transition**:

```tsx
function FilterableList({ items }: { items: Item[] }) {
  const [text, setText] = useState("");
  const deferredText = useDeferredValue(text);          // lags behind while rendering is busy
  const visible = useMemo(
    () => items.filter(i => i.name.toLowerCase().includes(deferredText.toLowerCase())),
    [items, deferredText]);
  return <>
    <input value={text} onChange={e => setText(e.target.value)} aria-label="Filter" />
    <div style={{ opacity: text !== deferredText ? 0.6 : 1 }}>
      <List items={visible} />
    </div>
  </>;
}
```

React renders transitions **interruptibly**: if the user types again, React abandons the stale render and starts the new one. The input never freezes. `useTransition` does the same for state updates you trigger (`startTransition(() => setTab("reports"))`).

## Fix 4: Virtualize long lists

Rendering 10,000 rows creates 10,000+ DOM nodes — slow to render, scroll and update. **Virtualization** (windowing) renders only the rows visible on screen plus a small buffer:

```tsx
import { useVirtualizer } from "@tanstack/react-virtual";

function BigList({ rows }: { rows: Row[] }) {
  const parentRef = useRef<HTMLDivElement>(null);
  const v = useVirtualizer({ count: rows.length, getScrollElement: () => parentRef.current,
                             estimateSize: () => 48, overscan: 8 });
  return (
    <div ref={parentRef} style={{ height: 600, overflow: "auto" }}>
      <div style={{ height: v.getTotalSize(), position: "relative" }}>
        {v.getVirtualItems().map(item => (
          <div key={item.key} style={{ position: "absolute", top: 0, left: 0, right: 0,
                                       transform: `translateY(${item.start}px)`, height: item.size }}>
            <RowView row={rows[item.index]!} />
          </div>
        ))}
      </div>
    </div>
  );
}
```

Trade-offs: browser find-in-page (Ctrl+F) cannot see unrendered rows; screen readers need care (`aria-rowcount`, `aria-rowindex`). For moderately long lists, CSS `content-visibility: auto` is a simpler alternative that lets the browser skip rendering off-screen sections.

## Fix 5: Move heavy work off the render path

- Pre-compute on the server (Server Components, API) instead of in the browser.
- Do heavy computation in a **Web Worker** (parsing CSV, image processing, search indexing).
- Debounce expensive reactions to typing.

## Memory leaks in React apps

Signs: the tab gets slower the longer it is open. Causes: subscriptions, intervals, event listeners, or WebSockets created in effects without cleanup; caches that grow without bounds; detached DOM nodes held in refs or closures. Find them with DevTools → Memory → heap snapshots (take one, do an action 10 times, take another, compare).

## What comes next

You now know React deeply. React is not the only way to build interfaces, and other frameworks make different trade-offs in how they update the page. Chapter 11 surveys the landscape and gives a method for choosing a stack.

!!! summary "Chapter summary"
    - Measure first: React Profiler, Performance panel, bundle analyzer.
    - Ship less JS: Server Components, code-splitting, lazy-loading, lighter dependencies.
    - Avoid re-renders by structure: move state down, pass children, split contexts, use selectors.
    - Let the React Compiler memoize; manual memoization only where profiling shows a need.
    - Transitions and deferred values keep typing responsive during heavy updates.
    - Virtualize very long lists; move heavy work to the server or a worker; clean up effects.

!!! exercise "Exercises"
    1. Render a list of 5,000 items with a filter input. Profile typing. Then apply `useDeferredValue` and virtualization and compare.
    2. Find a component that re-renders on every keystroke elsewhere on the page and fix it by moving state down.
    3. Run a bundle analyzer on a project and remove or lazy-load the largest unnecessary dependency.

!!! quiz "Quiz"
    1. A context provider passes `value={{ user, setUser }}`. Why does every consumer re-render whenever the provider's parent re-renders, and what are two fixes?
    2. `const Row = memo(Row)` is used, but rows still re-render because the parent passes `onSelect={() => select(id)}`. Explain, and say what the React Compiler changes.
    3. Typing in a filter box feels laggy because each keystroke filters 10,000 rows. Name two React-level fixes and one structural fix.
    4. The bundle analyser shows a 300 KB date library used for one formatting call. What do you do?
    5. Why is "add `useMemo` everywhere" not a good default?
