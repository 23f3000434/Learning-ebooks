# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## HTML, CSS and Accessibility

**Checkpoint.** Speaking answers reveals gaps that reading hides.

1. A button is focusable by keyboard, activates with Enter and Space, and has the button role announced by screen readers; a div needs `tabindex`, key handlers and `role` added manually.
2. The parent creates a stacking context (for example with `transform`, `opacity` below 1 or `z-index` with positioning), so the child's z-index is compared only within it; the whole parent is ordered as one layer against its siblings.
3. Focus moves into the dialog when it opens, focus is trapped inside while open, Escape closes it, focus returns to the trigger on close, and it has `role="dialog"` with `aria-modal` and a label; background content is inert. The native `<dialog>` with `showModal()` provides most of this.
4. `px` is fixed; `em` is relative to the parent's font size (compounds); `rem` is relative to the root font size. Use `rem` for font sizes so user font preferences scale everything consistently.
5. Grid for two-dimensional layouts (page layout with header, sidebar, content, a card gallery); Flexbox for one-dimensional alignment (a navbar, buttons in a row).

## JavaScript and TypeScript

**Checkpoint.** Synchronous code first, then all microtasks, then the next task.

1. `3 3 3`: `var` is function-scoped, so all callbacks share one `i`, which is 3 when they run. Use `let` (a new binding per iteration).
2. `a d c b`: synchronous logs first, then the microtask (promise), then the timer task.
3. `===` compares without type conversion; `==` converts types first. Examples: `0 == ''` is true, `null == undefined` is true, `'0' == false` is true.
4. `function get<T, K extends keyof T>(obj: T, key: K): T[K]`.
5. `any` disables type checking; `unknown` accepts any value but requires narrowing before use. Use `unknown` for untrusted input (parsed JSON) and validate it; avoid `any`.

## React and Next.js

**Checkpoint.** Moving state closer to where it is used is usually better than memoising, because it removes the cause of the re-render.

1. React matches items by key; with indices, reordering makes React reuse the wrong component instances, so state (input text, focus) appears on the wrong item.
2. The effect uses a stale value when the prop changes, because it never re-runs. Include the dependency (and handle the object identity, for example by depending on its ID) and cancel or ignore outdated requests.
3. Use it for expensive calculations or to keep a stable reference that a memoised child or effect depends on; it is wasted for cheap calculations, since it adds memory and comparison cost.
4. Call `revalidatePath` or `revalidateTag` in the Server Action after the mutation, or mark the data as dynamic (no caching) where freshness matters; `router.refresh()` on the client.
5. Use state, effects, event handlers or browser APIs. Put interactive parts in a Client Component (`'use client'`) and pass server data to it as props.

## Browsers, Performance and Frontend Security

**Checkpoint.** A diagnosis names the cause and a fix for each metric; a list of generic tips is not a diagnosis.

1. The image is discovered late (loaded by JavaScript, CSS background or lazy-loaded). Put it in the HTML with `fetchpriority="high"` (and no `loading="lazy"`), or preload it; reduce render-blocking resources before it.
2. Each read forces the browser to recalculate layout synchronously after the previous write (layout thrashing). Batch reads, then writes.
3. Only scripts with the server-generated nonce (or trusted sources) run, so injected `<script>` tags and inline handlers are blocked even if markup injection exists.
4. When updates flow only from server to client (notifications, dashboards), over plain HTTP with automatic reconnection; WebSockets are for frequent two-way messages.
5. Lighthouse is one lab run on a simulated device and network; real users have slower devices, networks, caches and interactions (INP) that the lab does not capture. Check field data (CrUX or RUM).

## Frontend Coding Exercises and System Design Prompts

**Checkpoint.** Edge cases are what distinguish a passing answer from a strong one.

1. Debouncing input, cancelling or ignoring outdated responses (race conditions), caching results, and keyboard navigation and accessibility; also loading, empty and error states.
2. `function debounce(fn, ms) { let t; return function (...args) { clearTimeout(t); t = setTimeout(() => fn.apply(this, args), ms); }; }` Each call cancels the pending timer and starts a new one, so `fn` runs only after `ms` of quiet.
3. Do not insert them above the user's position (that shifts content). Show a "New posts" button that loads them at the top when clicked, and use cursor-based pagination for older posts.
4. `role="combobox"` on the input with `aria-expanded` and `aria-controls`, a `listbox` of `option`s, `aria-activedescendant` for the highlighted option, arrow-key navigation, Enter to select, Escape to close, and announced result counts.
5. Clarify requirements (features, users, devices, scale), agree on scope, and state the non-functional goals (performance, accessibility, offline) before drawing components.
