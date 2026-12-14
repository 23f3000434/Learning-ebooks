# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## HTML: The Structure of Every Web Page

**Checkpoint.** If Tab skips a link, it is probably not a real `<a href>`; fix the element instead of adding JavaScript.

1. Keyboard focus (Tab), activation with Enter and Space, the "button" role announced to screen readers, and form submission behaviour. The div needs `tabindex`, a role and key handlers to imitate them.
2. Without `name`, the value is not included in the submitted data. Without an associated label, a screen reader announces only "edit text" and clicking the label text does not focus the input.
3. The browser does not know the image's size, so it lays out the text first and pushes it down when the image arrives: a layout shift, measured by Cumulative Layout Shift (CLS). Setting `width` and `height` reserves the space.
4. Anyone can bypass the browser by editing the page or sending HTTP requests directly with tools like `curl`. The server must validate every input again.
5. `alt=""`. It tells screen readers to skip the image. With no `alt`, many screen readers read the file name; `alt="divider"` adds useless noise.

## CSS Fundamentals: How Styling Really Works

**Checkpoint.** `#buy` wins (specificity 1,0,0 beats 0,2,0 and 0,0,1). With `!important` on `a { }`, the important declaration wins over normal ones regardless of specificity.

1. `#nav .item a` has (1,1,1); `.menu .item a:hover` has (0,3,1). The ID column is compared first, so red wins even while hovering.
2. content-box: 200 + 2×20 + 2×2 = 244px. border-box: 200px (padding and border are inside the width).
3. 30px. Adjacent vertical margins of block elements collapse to the larger one; they do not add.
4. The heading is 1.5 × 16 = 24px. `em` is relative to the parent's font size, so the child is 2 × 24 = 48px.
5. `z-index` only compares elements within the same stacking context. If the 9999 element is inside a parent that creates a stacking context (for example with `transform`, `opacity < 1` or its own `z-index`) and that parent sits below the other element, the child cannot escape it.

## Layout: Flexbox, Grid and Responsive Design

**Checkpoint.** If the cards overflow at small widths, check for fixed widths in pixels and replace them with `minmax()` or `flex-basis` plus wrapping.

1. Free space 600px is shared 1:2, so 200px and 400px. With a 30px gap, 570px is shared: 190px and 380px.
2. 700 ÷ 200 = 3.5, so 3 columns fit. The leftover space is shared by `1fr`: each column is 700 ÷ 3 ≈ 233.3px.
3. `min-width: 0` on the flex item. Flex items default to `min-width: auto`, which prevents them from shrinking below their content's minimum width (the unbreakable URL).
4. When a component's layout should depend on the space it is given, not the screen. For example, a product card that is horizontal in a wide main column but vertical in a narrow sidebar on the same screen.
5. Grid, because it is a two-dimensional layout. For example: `"header header" "sidebar main" "footer footer"` with `grid-template-columns: 240px 1fr`.

## JavaScript Part 1: The Language Basics

**Checkpoint.** `"object" "a" 0 "51" 4 false`. `typeof null` is a historic bug; `||` replaces any falsy value while `??` only replaces `null`/`undefined`; `+` with a string concatenates; `-` converts to numbers; two different arrays are different references.

1. `[1, NaN, NaN]`. `map` passes `(value, index)`; `parseInt("1", 0)` uses base 10 → 1; `parseInt("2", 1)` has an invalid base → NaN; `parseInt("3", 2)`: "3" is not a binary digit → NaN. Use `.map(Number)` or `.map(s => parseInt(s, 10))`.
2. `["x", "y"]`. Spread copies only the top level; `tags` still points to the same array. Use `{ ...a, tags: [...a.tags] }` or `structuredClone(a)`.
3. `0 || 10` gives 10, because 0 is falsy; `0 ?? 10` gives 0. For a quantity, 0 is a valid value, so use `??`.
4. The default sort converts values to strings and compares them as text ("10" < "9"). Use `.sort((x, y) => x - y)`.
5. A date-only string is parsed as UTC midnight, while the user meant 00:30 in India (UTC+05:30), which is 19:00 UTC on 28 February. Store and compare instants in UTC, convert user input using the user's time zone explicitly, and convert back only for display (the `Temporal` API makes this explicit).

## JavaScript Part 2: Scope, Closures, this, Prototypes and Modules

**Checkpoint.** The count lives in a local variable of `makeCounter`; each call creates a new variable, captured by that call's functions.

1. `3 3 3` with `var`: there is one function-scoped `i`, and by the time the timers run the loop has finished with `i = 3`. With `let`, each iteration gets a new binding, so it prints `0 1 2`.
2. It throws a `TypeError`: `this` depends on how a function is called; `g()` has no receiver and modules run in strict mode, so `this` is `undefined`. Fix with `o.f.bind(o)` or call it as `o.f()` (or write `f` as a closure that does not use `this`).
3. Both declarations are hoisted. `var` is initialised to `undefined` at the start of the function. `let`/`const` stay uninitialised until the declaration line; accessing them before that (the temporal dead zone) throws a `ReferenceError`.
4. `function debounce(fn, ms) { let timer; return (...args) => { clearTimeout(timer); timer = setTimeout(() => fn(...args), ms); }; }`. The closure keeps `timer`, so each call can cancel the previous scheduled call.
5. The bundler puts `chart.js` and its dependencies in a separate file that is only downloaded when the user clicks. The initial bundle is smaller, so it downloads and runs faster.

## JavaScript Part 3: Asynchronous Code and the Event Loop

**Checkpoint.** `A D C B`. Synchronous code runs first; the promise callback is a microtask (runs as soon as the current task ends); the timer is a task in the task queue (runs after microtasks).

1. Sequential: 100 + 200 + 300 = 600 ms. `Promise.all`: about 300 ms (the slowest). If one fails, `Promise.all` rejects immediately with that error; use `Promise.allSettled` to get all results.
2. No; `fetch` only rejects on network failure. Check `if (!res.ok) throw new Error(\`HTTP ${res.status}\`)`.
3. A race condition (out-of-order responses). Fix by aborting the previous request with `AbortController`, or by ignoring responses whose query is no longer the current one (a request ID check).
4. Nothing else runs: timers are delayed, the page does not repaint and other clicks wait in the queue. The page appears frozen for 2 seconds.
5. Backoff stops clients from hammering a struggling server; jitter spreads retries so thousands of clients do not retry at the same instant. Non-idempotent requests (such as a POST creating a payment) must not be retried automatically unless they carry an idempotency key.

## The DOM and Events: Making Pages Interactive

**Checkpoint.** `textContent` treats the input as text, so the browser never parses it as HTML.

1. Events bubble up from the clicked element to its ancestors. One listener on the parent can check `event.target.closest("li")`. It uses less memory, needs no rebinding when rows are added, and is simpler.
2. Any HTML in `userComment` is parsed and can run script (XSS), stealing sessions or acting as the user. Create elements and set `textContent`, or sanitise with a trusted library if HTML is truly required.
3. `a` then `b`, in document order, after parsing finishes (both `defer`). `c` runs as soon as it downloads, possibly before or between them, and before parsing finishes.
4. Each iteration writes a style and then reads `offsetWidth`, forcing a synchronous layout every time (layout thrashing). Read all widths first, then write all heights (or use `requestAnimationFrame`).
5. `event.preventDefault()`. Without it, the browser performs the default form submission, which navigates away.

## Browser APIs and Storage

**Checkpoint.** The URL is the right home for shareable state; `localStorage` for small, per-device preferences.

1. Any script on the page can read `localStorage`, so an XSS bug can steal the token and use it from anywhere. An `HttpOnly` cookie cannot be read by JavaScript; XSS can still make requests while the user is on the page, but cannot take the token away.
2. SSE: data flows only server → client, it runs over normal HTTP (works with proxies and HTTP/2), and the browser's `EventSource` reconnects automatically and can resume with `Last-Event-ID`.
3. WebSocket (bidirectional, low latency). On disconnect, reconnect with exponential backoff and jitter, then re-sync missed messages (for example, fetch messages after the last known ID).
4. `localStorage` is synchronous: each call blocks the main thread while data is written, and it is limited to about 5 MB. Use IndexedDB, which is asynchronous and holds much more.
5. The service worker serves the cached file and keeps running until all tabs using it close. Fixes: use content-hashed file names so new HTML references new files, and implement an update flow (`skipWaiting`/`clients.claim` or a "new version available, reload" prompt).

## TypeScript: JavaScript With Types

**Checkpoint.** With a discriminated union, TypeScript narrows `state` inside each `case`, so `data` exists only in the success branch.

1. `res.json()` returns `any`, and the annotation only tells the compiler what you hope; there is no check at runtime (types are erased). The API returned data without `email`. Validate at runtime with a schema (for example Zod's `User.parse(json)`).
2. `any` turns off checking: `value.foo` compiles even if it is wrong. `unknown` forces you to narrow first: `value.foo` is an error until you check the type (for example with `typeof` or a schema).
3. `function first<T>(arr: readonly T[]): T | undefined`.
4. `Partial<User> & Pick<User, "id">` (or `Pick<User, "id"> & Partial<Omit<User, "id">>`); `Pick<User, "id" | "name">`.
5. Add a `default` case that assigns the value to a variable of type `never`: `const _exhaustive: never = state;`. If a member is unhandled, its type is not `never` and compilation fails.

## Frontend Tooling: npm, Bundlers, Linters and Formatters

**Checkpoint.** Hashes change when content changes, which lets the files be cached for a year safely (Book 00, Chapter 6). Deploy everything in `dist/`.

1. `^1.4.2` allows any version ≥1.4.2 and <2.0.0; `~1.4.2` allows ≥1.4.2 and <1.5.0. The lock file pins the exact versions (including nested dependencies) so every install is identical; ranges alone could install a different, possibly broken, version tomorrow.
2. `npm ci` installs exactly what the lock file says, fails if `package.json` and the lock file disagree, and starts from a clean `node_modules`. `npm install` may update the lock file.
3. The library is published only as CommonJS (tree shaking needs ES modules), or it is marked as having side effects (or its modules have top-level side effects), so the bundler must keep the code.
4. Variables with the `VITE_` prefix are inserted into the JavaScript bundle. The secret key becomes public to every visitor and must be revoked immediately. Secrets belong only on the server.
5. ESLint finds likely bugs and bad patterns (unused variables, missing `await`); Prettier only formats. Hooks give fast feedback before commit; CI enforces the rules for everyone, because hooks can be skipped.

## Guided Project: A Weather Dashboard in Vanilla TypeScript

**Checkpoint.** A clear error state is a value your render function handles, not an exception that escapes to the console.

1. The `error` state with a readable message and a Retry action (plus cached data if available). Because `render` switches over every member of the union, forgetting the error case is a compile error.
2. Reading the old array as the new format produces wrong values or crashes. Store a version number with the data, validate what you read (with the same schema approach), migrate old formats, and fall back to empty state if parsing fails.
3. Lost focus or cursor position if the input is re-created, and wasted work that makes typing laggy. Debounce the search, render only the parts that changed, and keep the input outside the re-rendered region.
4. External data can change format, contain missing fields or be wrong; types are erased at runtime, so without validation the error appears later as a confusing crash far from its cause.
5. Everything in `dist/`. Hashed assets (JS, CSS, images with hashes) can be cached for a year with `immutable`; `index.html` must be revalidated (`no-cache`) so users get new asset references after each deploy.
