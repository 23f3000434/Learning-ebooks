# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## How Browsers Turn Bytes Into Pixels

**Checkpoint.** On slow devices, long JavaScript tasks before first paint are usually the biggest factor after the network.

1. At least 3 × 150 = 450 ms of sequential round trips before the CSSOM is complete. Remove `@import` chains: list stylesheets directly in HTML (or bundle them) so they download in parallel.
2. `transform` and `opacity`: the compositor can apply them to an existing layer on the GPU without recalculating layout or repainting.
3. About 8.3 ms. Any JavaScript running during scrolling must finish within a few milliseconds, or frames are dropped.
4. Parsing, compiling and running JavaScript is CPU work, and mid-range phones are about 3–5× slower than laptops; the download time is the same, but the main-thread cost is several times larger.
5. Parsing stops at the script, which must be downloaded and executed before parsing continues, because the script could modify the document.

## Core Web Vitals and Measuring Performance

**Checkpoint.** Field data reflects real devices, networks, cache states and user behaviour; the lab uses one simulated profile.

1. Nearest rank: ceil(0.75 × 8) = 6th value = 2.6 s. It fails the 2.5 s "good" threshold.
2. FID measured only the input delay of the first interaction. INP considers all interactions on the page and measures to the next paint: input delay plus processing time plus presentation delay.
3. No. Shifts within 500 ms after a user input are excluded (`hadRecentInput`), because the user expects a change after acting.
4. Real users have slower devices and networks than the lab profile, they have third-party scripts or logged-in content the lab does not see, they interact with the page (INP), and cache states differ.
5. For example: total JavaScript on the route ≤ 170 KB compressed (bundle size check), and Lighthouse CI LCP ≤ 2.5 s with 4× CPU throttling; also CLS ≤ 0.1 in a Playwright test.

## Loading Performance: Network, Resources, Images and Fonts

**Checkpoint.** The LCP resource should not wait for JavaScript or CSS to discover it.

1. Lazy images are deferred until layout shows they are near the viewport, so the request starts late, after layout, instead of immediately.
2. The compressed size (35 KB) affects download time; the uncompressed size (120 KB) affects parsing, compiling and execution.
3. `font-display: block` (or the default) hides text while the font loads. `font-display: swap` shows a fallback font immediately but can cause a layout shift when the web font arrives; fix that with metric-matched fallback fonts (`size-adjust`).
4. When you will certainly fetch from another origin soon (for example an image CDN): it opens DNS, TCP and TLS early. Each preconnect uses CPU and network; unused ones waste them and compete with critical requests.
5. Responsive images: `srcset` with several widths (for example 400w, 800w, 1200w) and `sizes` describing the display width. The browser picks the smallest candidate that fits the display size and pixel density, in a modern format such as AVIF or WebP.

## JavaScript and Main-Thread Performance

**Checkpoint.** Recording the size before and after proves the change mattered.

1. Update the UI immediately (show "working…"), then split the work into chunks and `await scheduler.yield()` (or `setTimeout(0)`) between chunks so the browser can paint and handle input; or move it to a worker.
2. A facade is a lightweight placeholder (a button that looks like the widget) that loads the real widget only when the user interacts. It removes the 400 KB from the initial load.
3. Smaller bundles (no polyfills and down-compiled code) and faster execution (native features run faster than transpiled versions).
4. Event listeners or subscriptions not removed on unmount, caches that grow without limits, detached DOM nodes still referenced, and timers or intervals left running.
5. The DOM is not thread-safe and belongs to the main thread. Workers send results with `postMessage`, and the main thread updates the DOM.

## Caching at Every Layer

**Checkpoint.** Personalised data must never be stored by shared caches.

1. The response was marked cacheable by shared caches (for example `public, max-age=...` or no directive with CDN defaults). Personalised responses need `Cache-Control: private, no-store` (or at least `private`), and the CDN must not cache responses with cookies or authorization.
2. At 30 s: served fresh from cache. At 300 s: stale but within the revalidate window, so the cached copy is served immediately and a background refresh fetches a new one. At 900 s: beyond the window, so the request waits for the server.
3. A new version has a new file name, so the old cached file is never requested for the new release; only HTML (which references the new names) must be fresh.
4. An `unload` event handler, `Cache-Control: no-store` on the document, open connections such as WebSockets not closed on `pagehide` (in some browsers), or use of certain APIs while the page is hidden.
5. Up to about 5 + 1 + 10 = 16 minutes if each layer refreshed just before the source changed. Reduce it by invalidating on change (purge or tag-based revalidation at the CDN, delete the Redis key on update, invalidate the query on mutation) or by shortening layers for price data.

## Rendering Performance, Layout Stability and a Performance Culture

**Checkpoint.** Reserve space, match fallback font metrics, or overlay late content instead of inserting it into the flow.

1. Changing `left` changes layout, so every frame needs layout, paint and composite on the main thread. `transform` only changes how an existing layer is composited, done by the compositor without layout or paint.
2. Each promoted element becomes its own compositor layer, using GPU memory and increasing compositing work; too many layers cost more than they save.
3. Overlay it (fixed position at the bottom or top over content) instead of inserting it into the document flow, or reserve its space in the server-rendered HTML.
4. Performance budgets checked in CI (bundle size, Lighthouse CI), field monitoring with alerts on p75 regressions, and ownership (someone accountable who reviews trends regularly).
5. Moving static parts to Server Components and lazy-loading reviews and chat: less JavaScript to hydrate means less main-thread work at load.

## Frontend Performance, Measured: Interactions, Layout, Shifts and Loading

**Checkpoint.** Ratios are what transfer between machines; absolute numbers do not.

1. INP is the time from the input until the next frame is painted. Yielding lets the browser paint feedback after the first short chunk, so the interaction's next paint happens within about 32 ms; the remaining work happens in later tasks.
2. About (131 − 1.8) / 1,000 ≈ 0.13 ms per forced layout. It depends on how much of the document must be laid out (DOM size and complexity of the affected styles).
3. About 4 × 218 ≈ 870 ms, nearly a second. Virtualisation (render only visible rows, about 50) makes the cost roughly independent of list length.
4. Chrome ignores low-entropy images (like solid colours) as LCP candidates. A team testing with placeholder images could see a different LCP element (or none) than real users with real photos, and optimise the wrong element.
5. Without preload: CSS and JS (in parallel) 0–400 ms → script inserts the image → image 400–800 ms → paint ≈ 820 ms. With preload: CSS, JS and image all start at 0 and finish around 400 ms → paint ≈ 440 ms. The image request no longer waits for discovery.
