# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## Why Frameworks Exist, and React's Mental Model

**Checkpoint.** With `key={product.id}`, React moves the existing card instances. With index keys, the state stays at position 0, 1, 2 while the data moves, so toggles appear on the wrong products.

1. The first row now shows row 2's data but an empty input, and the typed text appears in the second row next to row 3's data. With index keys React keeps the components at keys 0 and 1 and removes the last one, so component state (the uncontrolled input) stays at positions while the data shifts up by one. Use stable IDs as keys.
2. The state is lost: the component's position in the tree changed (a different parent element type at that position), so React unmounts the old `Counter` and mounts a new one.
3. The render function must be pure because React may call it several times (Strict Mode deliberately calls it twice in development) or render without committing (concurrent rendering). Side effects would run repeatedly or for renders that are thrown away. Put them in event handlers or effects.
4. All of its children re-render (their functions run again) unless memoised. The DOM is only changed where the new output differs from the previous one (reconciliation).
5. An element is a plain object describing what to render (`{ type: Button, props: {...} }`). A component is the function that, when React calls it, returns elements.

## State, Events and Hooks

**Checkpoint.** The first handler adds 1: all three calls compute `count + 1` from the same snapshot. The second adds 3: each updater receives the latest pending value.

1. The interval's callback closed over the first render's `seconds` (0), so it always sets 1. Use the updater form `setSeconds(s => s + 1)` (or include `seconds` in the dependencies and recreate the interval).
2. `options` is a new object on every render, so the dependency changes every time (dependencies are compared by reference). Move the object outside the component, create it inside the effect, or depend on the primitive `region`.
3. It causes an extra render with stale data and duplicates state. Compute `fullName` during render: `const fullName = firstName + " " + lastName`.
4. When a value must persist between renders but should not cause a re-render when it changes: a DOM node (to focus it), a timer ID, the previous value of a prop, or a mutable counter for analytics.
5. Every component that reads the context with `useContext` re-renders when the provider's value changes. Limit it by splitting contexts (theme separate from fast-changing data), keeping the value stable, and only reading the context in the components that need it.

## Data Fetching, Server State, Suspense and Error Boundaries

**Checkpoint.** Shared query keys mean shared cache entries; the second component reads the same data rather than making a new request.

1. The data is stale immediately, so the query refetches on window focus (showing the cached data meanwhile). Countries rarely change, so a long `staleTime` such as a day (or `Infinity`) is appropriate.
2. user → orders → items: three sequential round trips (plus N item requests). Fetch in parallel where data does not depend on earlier results, fetch on the server, or provide an API endpoint that returns orders with items in one request.
3. Error boundaries only catch errors during rendering (and lifecycle). Event handlers run outside rendering, so use `try/catch` (or the mutation's `onError`) and set error state to display.
4. All statuses share one cache entry, so switching filters shows the wrong data. Include every input in the key: `["orders", { status }]`.
5. Stop polling when the order reaches a final state; pause polling when the tab is hidden; use SSE or WebSocket push instead (and refetch on reconnect). Also apply backoff after errors.

## Forms in React: Validation, Actions and Optimistic UI

**Checkpoint.** Client validation is a convenience; the server's check is the one that protects data.

1. Client: disable the button while submitting, and ignore repeated submits in the handler. Server: an idempotency key (unique per payment attempt) so a repeated request returns the first result instead of charging again.
2. Screen readers announce the error when the field is focused and know the field is invalid. Move focus to the first invalid field (or an error summary) so keyboard and screen reader users find the problem.
3. Validation fails (string, not number) or the value is coerced unexpectedly. Parse explicitly (`z.coerce.number()` or a decimal string schema), then convert to the smallest unit (49,950 paise) before storing; never rely on floating point for money.
4. The form is a real HTML form whose action works on the server, so it submits and the server responds even without JavaScript; JavaScript only adds a better experience (pending states, no full reload).
5. Roll back to the server's real state and show an error explaining the change did not save (with a way to retry). The optimistic value briefly appeared, then reverted.

## State Architecture: Where Every Piece of State Should Live

**Checkpoint.** If something has two homes, one is a stale copy waiting to cause a bug; keep one source and derive the rest.

1. 2⁴ = 16 combinations; only a handful are meaningful (idle, editing, loading, success, error). A state machine has one current state from a fixed list, with explicit transitions, so `isLoading && isSuccess` cannot happen.
2. Refreshing loses the search, and links cannot be shared or bookmarked; Back does not restore the previous filters. Put them in the URL query string.
3. It can disagree with the items (one updated, the other not). Compute the total from the items when needed.
4. The settings page updates the server and the query cache, but the global store keeps the old copy, so the header still shows the old name. Keep server data in the query cache only and read it from there.
5. Every consumer re-renders on every change. For fast-changing shared state, use a store with selectors (such as Zustand) so components re-render only when their slice changes.

## Next.js, Server Components and Rendering on the Server

**Checkpoint.** Server Component code runs only on the server, so it never reaches the client bundle.

1. Marketing: SSG. Hourly price: ISR (revalidate by time or by tag on price change). Personalised dashboard: SSR (or streaming SSR). Admin tool behind login: CSR is acceptable (no SEO needs), though SSR also works.
2. An error that functions cannot be passed to Client Components (props must be serialisable). Server Component output is sent as data; a function cannot be serialised. Define the handler inside the Client Component or pass a Server Function.
3. No. Server Functions are public HTTP endpoints; anyone can call them with any arguments. Authenticate, authorize and validate inside the function.
4. Everything imported below a `"use client"` boundary becomes client JavaScript. A small leaf boundary keeps the rest of the page as Server Components that send no JavaScript.
5. The output depends on time, which differs between server and client renders. Render time-dependent values only on the client (in an effect or a client-only component), or pass the server's value as data so both render the same thing.

## Styling React Apps and Building Design Systems

**Checkpoint.** Themes work by swapping token values; components never mention raw colours.

1. Semantic tokens express meaning, so themes and rebranding change one mapping (danger → a different red, or a dark-mode value) instead of every component.
2. Styles are computed and injected at runtime, adding JavaScript and slowing rendering; it also complicates server rendering and streaming (style injection order).
3. Extend the native element's props (for example `ComponentProps<"button">`) and spread them onto the `<button>`, adding only the design-system props (variant, size).
4. Spacing between components depends on where they are used; margins inside the component fight with layouts. Let the parent control spacing (gap, stack components).
5. Visual regression tests (Storybook stories with screenshot comparison, such as Chromatic or Playwright screenshots).

## Accessibility in Modern Web Apps

**Checkpoint.** Losing focus to `<body>` means a keyboard user must start again from the top of the page.

1. No: body text needs 4.5:1, and 2.5:1 fails. `#595959` at 7:1 passes AA (and AAA).
2. Move focus into the dialog when it opens; keep Tab cycling inside it; close on Escape; return focus to the element that opened it. (Using the native `<dialog>` with `showModal()` provides most of this.)
3. The toast is inserted visually but nothing tells assistive technology to announce it. Use a live region (`role="status"` or `aria-live="polite"`) that already exists in the DOM, and put the message text into it.
4. No role (it is not announced as a listbox/combobox), no accessible name, and no state (expanded/selected); also no keyboard support. The simplest fix is a native `<select>`, or a headless accessible library.
5. Move focus to the new page's main heading (or main region) and announce the new page title, so screen reader and keyboard users know the content changed.

## Testing Frontend Applications

**Checkpoint.** Tests that survive refactoring test behaviour; tests that break on renames test implementation.

1. It tests implementation: refactoring to a reducer breaks it even though behaviour is identical, and it passes even if the dialog never appears. Assert what the user sees: the dialog role is visible after clicking.
2. A fixed sleep guesses how long rendering takes; on a slow CI machine 500 ms is sometimes not enough. Use `findBy...` queries or `waitFor`, which retry until the condition holds (or time out).
3. MSW intercepts real HTTP requests, so the test exercises your actual fetching code, parsing and error handling; mocking the function skips all of it.
4. On end-to-end or integration tests of the most critical journeys (sign-in, checkout or the core workflow), because failures there cost the most and those tests cover many components at once.
5. Coverage only shows that lines ran, not that results were checked or that important cases (edge inputs, error paths, combinations) were tested.

## React Performance: Measure, Then Fix

**Checkpoint.** The point is the order: measure, then change one thing, then measure again.

1. A new object is created on every render, so the context value changes by reference and every consumer re-renders. Memoise the value, split it into separate contexts, or move state lower.
2. A new function is created on every render, so `memo`'s shallow prop comparison sees a change. The React Compiler memoises such values automatically, so manual `useCallback` is rarely needed.
3. `useDeferredValue` (render the list from a deferred value) or `startTransition` for the filter update; virtualise the list so only visible rows render; or filter on the server/in a worker.
4. Replace it with `Intl.DateTimeFormat` (built in) or a small, tree-shakable function import, then confirm the bundle shrank.
5. Memoisation itself costs memory and comparison time, adds complexity and bugs (stale dependencies), and helps only where profiling shows expensive repeated work.

## The Framework Landscape and Choosing Your Stack

**Checkpoint.** In React the component function runs again; with signals, only the specific effect or text node bound to the counter updates.

1. React: the parent component and its children re-render (unless memoised), then React diffs. Solid/Svelte 5: only the computations and DOM nodes that read the counter's signal update; component functions do not re-run.
2. Islands (for example Astro): static HTML with JavaScript only for the interactive parts, so very little JavaScript ships.
3. React: team knowledge, ecosystem and hiring matter more than a benchmark for most dashboards. Evidence of real user-facing performance problems that React cannot fix after profiling, or a team already experienced in the other framework, could change it.
4. Re-running component code on the client to rebuild state and attach handlers; Qwik serialises state and listeners into the HTML and loads code only when an interaction needs it.
5. React Native (shared React skills and logic, native UI; some platform-specific work and native modules) and Capacitor (reuse the web app inside a native shell; less native feel and performance). Flutter is another option (one codebase, but Dart instead of web skills).
