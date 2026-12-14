# Case Study: Design an Autocomplete / Typeahead Component

## Where we are

Chapters 1–5 gave the framework and the design areas. This first case study applies them to an autocomplete (typeahead) component: it touches requirements, component API design, data fetching races (Book 01, Chapter 6), caching (Chapter 3), accessibility with keyboard and screen readers (Book 02, Chapter 8) and performance.

Ideas this chapter uses:

- **Debounce**: delay an action until input has paused for a set time (Book 01, Chapter 5).
- **AbortController**: a browser API that cancels an in-flight `fetch` (Book 01, Chapter 6).
- **Combobox pattern**: the WAI-ARIA pattern for an input with a popup list of suggestions, controlled with arrow keys.

A classic "component design" question. It looks small, but it tests performance, networking, caching, accessibility and API design at once. Used everywhere: search bars, address fields, mentions (@user), command palettes.

## Requirements

**Clarifying questions and assumed answers:**

- Generic reusable component or one product's search? → **Reusable component** used by several teams (search bar, user picker, city picker).
- Data source? → Remote API (large dataset) **and** local lists (small).
- Result types? → Text by default; teams can render custom items (avatar + name).
- Devices? → Desktop and mobile web.
- Accessibility? → WCAG 2.2 AA, full keyboard and screen reader support.

**Functional:**

1. Show suggestions as the user types.
2. Navigate suggestions with keyboard and mouse/touch; select one.
3. Customizable item rendering, minimum query length, debounce, max results.
4. Loading, empty ("No results"), and error states.

**Non-functional:**

- Feels instant: suggestions within ~100–300 ms on a good network.
- Does not overload the server (not one request per keystroke).
- Correct under races (old responses never overwrite new ones).
- Accessible (combobox pattern).

## Architecture

```text
┌──────────────────────────── <Autocomplete> ─────────────────────────────┐
│  Input (combobox role)  ──onChange──►  Controller (state machine)        │
│                                          │                               │
│                                          ├─► debounce ─► Data source     │
│                                          │               (fetch fn,      │
│                                          │                cache, abort)  │
│                                          ▼                               │
│  Listbox (popup) ◄── results / highlightedIndex / status                 │
│    └─ Option × N  (renderItem from props)                                │
└──────────────────────────────────────────────────────────────────────────┘
```

Split into: a **headless hook** `useAutocomplete` (logic, state, keyboard, ARIA props) and a **default UI** built on it. Teams needing custom UI use the hook directly. This is the headless-component pattern.

## Data model (component state)

```typescript
type Status = "idle" | "loading" | "success" | "error";
type AutocompleteState<T> = {
  query: string;
  results: T[];
  status: Status;
  isOpen: boolean;
  highlightedIndex: number;      // -1 = none
  error?: string;
};
```

Plus a **cache**: `Map<string, { results: T[]; at: number }>` keyed by normalized query (trimmed, lowercased), with size limit (LRU, e.g., 100 entries) and TTL (e.g., 5 minutes).

!!! challenge "Checkpoint: handle the race"
    Build a minimal autocomplete against a public API (or a mock with random delays of 50–800 ms). Type quickly. You are ready to continue if the displayed suggestions always match the current input text, even when responses arrive out of order.

## Interface (component API)

```typescript
type AutocompleteProps<T> = {
  label: string;                                         // required: accessible name
  fetchSuggestions: (query: string, signal: AbortSignal) => Promise<T[]>;
  getItemKey: (item: T) => string;
  getItemLabel: (item: T) => string;                     // text placed in the input on select
  renderItem?: (item: T, state: { highlighted: boolean }) => React.ReactNode;
  onSelect: (item: T) => void;
  minQueryLength?: number;                               // default 1
  debounceMs?: number;                                   // default 200
  maxResults?: number;                                   // default 8
  placeholder?: string;
  emptyMessage?: string;
};
```

Server API for a search use case:

```text
GET /api/suggest?q=red%20ru&limit=8
→ 200 { "items": [ { "id": "p1", "label": "Red Runner", "type": "product" }, ... ] }
Cache-Control: public, max-age=60
```

Server notes: prefix search over a precomputed index (a **trie** or search engine like Elasticsearch/OpenSearch/Typesense with edge n-grams); rank by popularity; cache popular prefixes at the CDN.

## Deep dives

### 1. Reducing requests

- **Debounce** (≈150–300 ms): wait until typing pauses. Trade-off: shorter = more responsive but more requests.
- **Minimum length** (e.g., 2 chars): one-letter queries are vague and expensive.
- **Cache** results by query: Backspace from "red r" to "red" shows cached results instantly.
- **Prefix filtering locally**: if the result for "red" was complete (fewer than limit), results for "red r" can be filtered from it locally without a request.
- **HTTP caching / CDN** for popular prefixes.

### 2. Race conditions

User types "re" then "red". The "re" request is slow and arrives **after** "red" → wrong results. Solutions (use both):

- **Abort** the previous request with AbortController when a new query starts.
- **Ignore stale responses**: compare the response's query to the current query before applying.

### 3. Keyboard and accessibility (WAI-ARIA combobox pattern)

```html
<label id="lbl" for="ac-input">Search products</label>
<input id="ac-input" role="combobox" aria-autocomplete="list"
       aria-expanded="true" aria-controls="ac-list"
       aria-activedescendant="ac-opt-2" autocomplete="off">
<ul id="ac-list" role="listbox" aria-labelledby="lbl">
  <li id="ac-opt-0" role="option" aria-selected="false">Red Runner</li>
  <li id="ac-opt-1" role="option" aria-selected="false">Red Rover Jacket</li>
  <li id="ac-opt-2" role="option" aria-selected="true">Red Rose Mug</li>
</ul>
<div aria-live="polite" class="visually-hidden">3 suggestions available</div>
```

| Key | Behavior |
|---|---|
| ArrowDown / ArrowUp | Open list; move highlight (wrap around) |
| Enter | Select highlighted item |
| Escape | Close list; second Escape clears input |
| Tab | Close list; move focus normally (optionally select highlighted) |
| Home / End | Move cursor in the input (do not hijack) |

Focus **stays in the input**; the highlighted option is communicated with `aria-activedescendant`. Announce result counts through a polite live region. Scroll the highlighted option into view. Use `onMouseDown` + `preventDefault` on options so clicking does not blur the input before selection.

### 4. Rendering performance

- Limit visible results (8–10). For huge lists (command palettes with 1,000s of local items), virtualize.
- Highlight the matched substring safely (split text into React nodes, never inject HTML).
- Keep the input update urgent; render results as a transition if they are expensive.

### 5. Mobile considerations

- `type="search"`, `enterkeyhint="search"`, sensible `autocapitalize="off"`, `autocorrect="off"`.
- The popup must not be hidden by the on-screen keyboard; consider a full-screen search view on small screens.
- Touch targets ≥ 44 px.

### 6. Error and edge states

- Network error: show a small inline "Couldn't load suggestions" with retry; never block typing.
- Empty results: "No results for 'xyz'".
- Very fast typers: debounce handles it; show loading indicator only if waiting > ~300 ms to avoid flicker.
- Special characters: always `encodeURIComponent`.
- Offline: use cache only; indicate offline.

## Summary of trade-offs

| Decision | Chosen | Alternative | Why |
|---|---|---|---|
| Request strategy | Debounce 200 ms + cache + abort | Throttle | Debounce sends fewer requests for typing |
| Component design | Headless hook + default UI | Single configurable component | Reuse across very different UIs |
| Focus model | `aria-activedescendant` | Moving real focus to options | Keeps typing uninterrupted |
| Cache | In-memory LRU with TTL | No cache / persisted | Fast backspace; bounded memory |


## What comes next

Autocomplete was one component. The next case study is a whole page with an endless, frequently changing list: a social news feed, with pagination, virtualisation, media, real-time updates and posting. Chapter 7 designs it.

!!! quiz "Quiz"
    1. Debounce of 300 ms vs throttle of 300 ms for autocomplete: which, and why?
    2. How many requests does typing "laptop" quickly send with a 250 ms debounce? With a minimum length of 2 and per-query caching, what happens when the user deletes back to "lap"?
    3. List the ARIA attributes the input needs in the combobox pattern and what each tells the screen reader.
    4. Why should the component be offered as a headless hook plus a default UI?
    5. The suggestion list contains user-generated product names. What security rule applies when highlighting the matched part?
