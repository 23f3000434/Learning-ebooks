# Frontend Coding Exercises and System Design Prompts

## Where we are

Chapters 1–4 covered knowledge questions. This chapter covers the practical rounds: UI coding (utility functions such as debounce and deep clone, and components such as autocomplete and modal) and frontend system design (for example a news feed or a collaborative editor), using the architecture of Book 03.

Ideas this chapter uses:

- **Debounce and throttle**: limiting how often a function runs during rapid events (Book 01, Chapter 6).
- **Frontend system design**: requirements, component architecture, data model, API, performance, accessibility and failure handling (Book 03, Chapter 1).
- **Race condition in UI**: an older response overwriting a newer one (Book 01, Chapter 6).

## How UI coding rounds work

You get 45–60 minutes to implement a utility function or a small component, usually in plain JavaScript/TypeScript or React. Interviewers watch how you clarify requirements, structure code, handle edge cases, test as you go, and talk through decisions. Start simple and working, then improve.

## Utility functions

### E1. Implement `debounce`

```typescript
function debounce<A extends unknown[]>(fn: (...args: A) => void, wait: number) {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const debounced = (...args: A) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), wait);
  };
  debounced.cancel = () => clearTimeout(timer);
  return debounced;
}
```

Follow-ups: `leading` option (fire on the first call), `flush()`, preserving `this` (use a regular function and `fn.apply(this, args)`).

### E2. Implement `throttle`

```typescript
function throttle<A extends unknown[]>(fn: (...args: A) => void, wait: number) {
  let last = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let pendingArgs: A | undefined;
  return (...args: A) => {
    const now = Date.now();
    const remaining = wait - (now - last);
    if (remaining <= 0) {
      last = now;
      fn(...args);
    } else {
      pendingArgs = args;                       // remember the latest call
      timer ??= setTimeout(() => {               // trailing call
        last = Date.now();
        timer = undefined;
        fn(...pendingArgs!);
      }, remaining);
    }
  };
}
```

### E3. Implement `Promise.all`

```typescript
function promiseAll<T>(items: Iterable<T | PromiseLike<T>>): Promise<Awaited<T>[]> {
  return new Promise((resolve, reject) => {
    const list = Array.from(items);
    const results = new Array(list.length);
    let done = 0;
    if (list.length === 0) return resolve([]);
    list.forEach((item, i) => {
      Promise.resolve(item).then((value) => {
        results[i] = value;                      // keep input order
        if (++done === list.length) resolve(results);
      }, reject);                                // first rejection wins
    });
  });
}
```

Discuss: order preservation, empty input, non-promise values, fail-fast. Follow-up: `allSettled`, or a version with a concurrency limit.

### E4. Run async tasks with a concurrency limit

```typescript
async function mapWithLimit<T, R>(items: T[], limit: number, fn: (item: T) => Promise<R>): Promise<R[]> {
  const results: R[] = new Array(items.length);
  let next = 0;
  async function worker() {
    while (next < items.length) {
      const i = next++;                          // safe: JS is single-threaded between awaits
      results[i] = await fn(items[i]);
    }
  }
  await Promise.all(Array.from({ length: Math.min(limit, items.length) }, worker));
  return results;
}
```

### E5. Implement an event emitter

```typescript
type Handler = (...args: any[]) => void;
class Emitter {
  private handlers = new Map<string, Set<Handler>>();
  on(event: string, fn: Handler) {
    if (!this.handlers.has(event)) this.handlers.set(event, new Set());
    this.handlers.get(event)!.add(fn);
    return () => this.off(event, fn);           // unsubscribe function
  }
  once(event: string, fn: Handler) {
    const off = this.on(event, (...args) => { off(); fn(...args); });
    return off;
  }
  off(event: string, fn: Handler) { this.handlers.get(event)?.delete(fn); }
  emit(event: string, ...args: unknown[]) {
    for (const fn of [...(this.handlers.get(event) ?? [])]) fn(...args);   // copy: handlers may unsubscribe
  }
}
```

### E6. Flatten a nested array to a given depth

```typescript
function flatten(arr: unknown[], depth = Infinity): unknown[] {
  const out: unknown[] = [];
  for (const item of arr) {
    if (Array.isArray(item) && depth > 0) out.push(...flatten(item, depth - 1));
    else out.push(item);
  }
  return out;
}
```

For very deep nesting, use an explicit stack to avoid recursion limits.

### E7. Deep equality

```typescript
function deepEqual(a: unknown, b: unknown): boolean {
  if (Object.is(a, b)) return true;
  if (typeof a !== "object" || typeof b !== "object" || a === null || b === null) return false;
  if (Array.isArray(a) !== Array.isArray(b)) return false;
  const ka = Object.keys(a), kb = Object.keys(b);
  if (ka.length !== kb.length) return false;
  return ka.every((k) => Object.prototype.hasOwnProperty.call(b, k) &&
                         deepEqual((a as any)[k], (b as any)[k]));
}
```

Mention what is out of scope unless asked: dates, maps, sets, cycles, prototypes.

### E8. Memoize a function

```typescript
function memoize<A extends unknown[], R>(fn: (...args: A) => R, key = (...args: A) => JSON.stringify(args)) {
  const cache = new Map<string, R>();
  return (...args: A): R => {
    const k = key(...args);
    if (!cache.has(k)) cache.set(k, fn(...args));
    return cache.get(k)!;
  };
}
```

Discuss cache growth (LRU limit), key collisions and memoizing async functions (cache the promise; remove it on rejection).

!!! challenge "Checkpoint: timed utilities"
    In 45 minutes, implement `debounce`, `throttle` and `deepClone` from memory with tests, including edge cases (leading call, `this` binding, cycles, Dates). You are ready to continue if all tests pass and you can explain the time and space complexity.

## Component exercises

### C1. Autocomplete / typeahead (React)

Requirements to clarify: data source, minimum query length, debounce time, keyboard navigation, highlighting, empty and error states.

```tsx
function Autocomplete({ search }: { search: (q: string, signal: AbortSignal) => Promise<string[]> }) {
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<string[]>([]);
  const [active, setActive] = useState(-1);
  const [status, setStatus] = useState<"idle" | "loading" | "error">("idle");

  useEffect(() => {
    if (query.trim().length < 2) { setItems([]); return; }
    const controller = new AbortController();
    const t = setTimeout(async () => {
      setStatus("loading");
      try {
        setItems(await search(query, controller.signal));
        setStatus("idle"); setActive(-1);
      } catch (e) {
        if ((e as Error).name !== "AbortError") setStatus("error");
      }
    }, 250);
    return () => { clearTimeout(t); controller.abort(); };      // debounce + cancel stale requests
  }, [query, search]);

  function onKeyDown(e: React.KeyboardEvent) {
    if (e.key === "ArrowDown") setActive((i) => Math.min(i + 1, items.length - 1));
    else if (e.key === "ArrowUp") setActive((i) => Math.max(i - 1, 0));
    else if (e.key === "Enter" && active >= 0) setQuery(items[active]);
    else if (e.key === "Escape") setItems([]);
  }

  return (
    <div>
      <input role="combobox" aria-expanded={items.length > 0} aria-controls="ac-list"
             aria-activedescendant={active >= 0 ? `ac-${active}` : undefined}
             value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={onKeyDown} />
      {status === "error" && <p role="alert">Search failed. Try again.</p>}
      <ul id="ac-list" role="listbox">
        {items.map((item, i) => (
          <li key={item} id={`ac-${i}`} role="option" aria-selected={i === active}
              onMouseDown={() => setQuery(item)}>{item}</li>
        ))}
      </ul>
    </div>
  );
}
```

Points to mention: debouncing, cancellation of stale responses, caching results per query, accessibility (combobox pattern), `onMouseDown` to beat input blur, and virtualization for very long lists.

### C2. Other common component prompts

| Prompt | Key points interviewers look for |
|---|---|
| Modal dialog | Native `<dialog>` or focus trap, Escape, inert background, return focus, portal |
| Tabs | Roving tabindex, arrow keys, `role="tablist"`/`tab`/`tabpanel`, URL sync |
| Infinite scroll feed | IntersectionObserver sentinel, cursor pagination, loading/error/end states, virtualization, scroll restoration |
| Star rating | Radio group semantics, keyboard, hover preview, half stars |
| Data table with sort/filter/pagination | Derived data with memoization, URL state, server vs client processing, accessible headers |
| Image carousel | Buttons with labels, autoplay pause on hover/focus, reduced motion, lazy loading |
| Progress bar / countdown timer | Timer cleanup, drift correction using timestamps, `role="progressbar"` |
| File uploader | Drag and drop plus input, type/size validation, progress, cancel, retries, presigned uploads |

## Frontend system design prompts

Use the **RADIO** structure (Book 03): **R**equirements, **A**rchitecture, **D**ata model, **I**nterface (API), **O**ptimizations. Spend the first 5–10 minutes clarifying requirements.

### D1. Design a news feed (like a social network home feed)

- **Requirements**: infinite feed of posts with text and images; like and comment; new posts indicator; works on slow mobile networks.
- **Architecture**: SSR first page for fast LCP and SEO where relevant; client-side pagination; server-state cache (TanStack Query) keyed by feed; components: Feed, Post, Composer, MediaViewer.
- **Data model**: normalized posts and users in the cache; cursor for pagination.
- **API**: `GET /feed?cursor=…&limit=20` returns posts plus `nextCursor`; `POST /posts/:id/like`; real-time new-post count via SSE or polling.
- **Optimizations**: virtualized list; image `srcset` and lazy loading with aspect ratios (no CLS); optimistic likes with rollback; prefetch next page near the end; skeletons; offline cache of the last feed; accessibility (feed semantics, focus management when new posts load).

### D2. Design an autocomplete search component used across a large site

- Requirements: debounced queries, keyboard and screen reader support, recent searches, highlighting, configurable data source.
- API of the component: `fetchSuggestions(query, signal)`, `renderItem`, `onSelect`, `minChars`, `debounceMs`.
- Optimizations: client cache (LRU per query), request cancellation, prefix reuse, server-side caching at the CDN for popular prefixes, error and empty states, internationalization (IME composition events).

### D3. Design a collaborative document editor (high level)

- Requirements: rich text, multiple users editing simultaneously, presence cursors, offline edits, version history.
- Architecture: editor framework (ProseMirror/Lexical/Tiptap) + CRDT (Yjs) for conflict-free merges; WebSocket sync service; persistence of document updates and snapshots.
- Key discussions: CRDT vs operational transformation; awareness (presence) channel; offline queue and merge; permissions per document; performance for large documents; autosave and history.

### D4. Other prompts to practise

Image-sharing app grid with upload; e-commerce product listing and checkout; chat application UI; video streaming player page; dashboard with real-time charts; design system for a company; travel booking flow with complex forms; Google-Docs-like comments panel; spreadsheet with formulas (virtualized grid, dependency graph for recalculation).

## What comes next

Book 15A is complete. Book 15B covers backend and system design interviews: HTTP and APIs, databases, Node.js, caching and queues, distributed systems, and DevOps, cloud and security.

!!! summary "Book 15A summary"
    You have model answers for HTML, CSS and accessibility; JavaScript and TypeScript fundamentals; React and Next.js; browser internals, performance and frontend security; plus implementations of the most common utility functions, component exercise checklists, and system design outlines using the RADIO framework. Practise each answer aloud and connect it to your own projects. Next: **Book 15B — Backend and System Design**.

!!! quiz "Quiz"
    1. In an autocomplete component, what four problems must you handle beyond showing results?
    2. Implement the core of `debounce` in a few lines and explain how it handles repeated calls.
    3. In a news-feed design, how do you handle new posts arriving while the user is scrolling?
    4. What are the key accessibility requirements for an autocomplete (combobox)?
    5. In a frontend design interview, what should you cover in the first five minutes?
