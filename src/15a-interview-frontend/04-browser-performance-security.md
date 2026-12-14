# Browsers, Performance and Frontend Security

## Where we are

Chapter 3 covered frameworks. This chapter covers the platform underneath and the concerns senior interviews focus on: how browsers render (Book 00, Chapter 7), measuring and improving performance (Book 04), frontend security (Book 09, Chapter 4) and real-time data (polling, SSE and WebSockets from Book 05, Chapter 8).

Ideas this chapter uses:

- **Critical rendering path**: the steps from HTML to pixels: parse, style, layout, paint, composite (Book 00, Chapter 7).
- **Core Web Vitals**: LCP, INP and CLS, measured at the 75th percentile of real users (Book 04, Chapter 1).
- **Same-origin policy**: the browser rule that isolates sites from each other (Book 09, Chapter 4).

## How browsers work

### Q1. What happens when you type a URL and press Enter? [J/M]

The browser parses the URL; checks caches; resolves the domain through DNS; opens a TCP connection (or QUIC for HTTP/3) and performs the TLS handshake; sends the HTTP request; the server (often through a CDN and load balancer) returns a response; the browser parses HTML into the DOM, fetches CSS, JS, images and fonts (CSS blocks rendering, synchronous scripts block parsing), builds the CSSOM, runs JavaScript, computes styles, layout, paint and compositing, and shows the page. Mention caching, redirects, HTTP/2 multiplexing and the critical rendering path for depth (Book 00, Chapter 7).

### Q2. Explain the critical rendering path. [M]

HTML → DOM; CSS → CSSOM; DOM + CSSOM → render tree; layout (geometry); paint (pixels); composite (layers on the GPU). Optimizing it means delivering critical HTML and CSS quickly, deferring non-critical JS, avoiding render-blocking resources, and prioritizing the LCP resource.

### Q3. What are reflow (layout) and repaint? How do you avoid layout thrashing? [M]

Layout recalculates element geometry; paint redraws pixels. Changing geometry (width, top, fonts) triggers layout and paint; changing colors triggers paint; `transform` and `opacity` can often be handled by the compositor alone. **Layout thrashing** happens when code alternates reading layout (`offsetHeight`) and writing styles in a loop, forcing synchronous layouts. Batch reads, then writes; use `requestAnimationFrame`; animate `transform`/`opacity`.

### Q4. Explain browser storage options. [J/M]

Cookies (small, sent with every request to their domain; use for sessions with HttpOnly); localStorage (synchronous, ~5 MB, strings, persists, readable by any script on the origin — never store tokens there); sessionStorage (per tab); IndexedDB (asynchronous, large, structured data, offline apps); Cache Storage (request/response pairs for service workers).

### Q5. What is a service worker? [M]

A script that runs in the background, separate from pages, acting as a programmable network proxy for its scope. It enables offline support and caching strategies (cache first, network first, stale-while-revalidate), background sync and push notifications. It requires HTTPS. Caching mistakes can serve stale apps indefinitely, so version caches and handle updates.

## Performance

### Q6. What are the Core Web Vitals? [J/M]

**LCP** (Largest Contentful Paint) — loading: good ≤ 2.5 s. **INP** (Interaction to Next Paint) — responsiveness: good ≤ 200 ms. **CLS** (Cumulative Layout Shift) — visual stability: good ≤ 0.1. Measured at the 75th percentile of real users. INP replaced FID in 2024.

### Q7. How do you improve LCP? [M]

Find the LCP element first. Reduce server response time (caching, CDN, edge); make the LCP resource discoverable early in the HTML (no lazy-loading it, `fetchpriority="high"`, preload if needed); optimize images (modern formats, correct sizes, `srcset`); remove render-blocking CSS and JS; preconnect to critical origins; use SSR/SSG so content is in the initial HTML.

### Q8. How do you improve INP? [M]

Keep the main thread free: break up long tasks (yield with `scheduler.yield()` or `setTimeout`), reduce JavaScript (code splitting, removing unused libraries, server components), avoid expensive re-renders, debounce costly handlers, move heavy computation to Web Workers, and give immediate visual feedback before slow work. Use the Performance panel and real-user INP attribution to find the slow interactions.

### Q9. How do you fix CLS? [J/M]

Always set `width`/`height` or `aspect-ratio` for images, videos and embeds; reserve space for ads and dynamic content; avoid inserting content above existing content; use `font-display` strategies with fallback font metrics adjustments (`size-adjust`); animate with transforms rather than layout properties.

### Q10. What is code splitting and tree shaking? [M]

Code splitting breaks the bundle into chunks loaded on demand (per route, or via dynamic `import()` for heavy components), so users download only what they need. Tree shaking removes unused exports during bundling; it relies on ES modules and side-effect-free code (`"sideEffects": false`).

### Q11. Explain HTTP caching headers for frontend assets. [M]

Fingerprinted assets (`app.3f9a1c.js`) get `Cache-Control: public, max-age=31536000, immutable` — a new deploy produces new file names. HTML gets `no-cache` (revalidate every time using `ETag`/`Last-Modified`) or a short `s-maxage` at the CDN with `stale-while-revalidate`. Personal data gets `private` or `no-store`.

### Q12. How do you optimize images and fonts? [M]

Images: AVIF/WebP, responsive `srcset`/`sizes`, correct dimensions, lazy-load below the fold, priority for the LCP image, an image CDN. Fonts: fewer families and weights, WOFF2, subsetting, `font-display: swap` or `optional`, preload the critical font, and metric-adjusted fallbacks to avoid layout shift. Prefer system fonts where acceptable.

### Q13. How do you set and enforce a performance budget? [S]

Define budgets on user metrics (LCP, INP, CLS at p75) and on resources (JavaScript KB per route, image weight, request count). Enforce in CI with Lighthouse CI and bundle-size checks that fail pull requests; monitor real-user metrics in production with alerts; review third-party scripts regularly; make performance an explicit part of design reviews.

!!! challenge "Checkpoint: diagnose a slow page"
    Take a real page and produce a short diagnosis: LCP element and its timing breakdown, the longest task affecting INP, and any layout shifts, using DevTools Performance and Lighthouse. You are ready to continue if your diagnosis names one specific fix for each metric with the expected improvement.

## Security

### Q14. What is XSS and how do you prevent it? [M]

Cross-site scripting: attacker-controlled content runs as script in your origin, able to act as the user. Prevent with framework escaping (avoid `innerHTML`/`dangerouslySetInnerHTML` with user data), sanitizing rich HTML with DOMPurify, validating URL schemes (no `javascript:`), a strict Content Security Policy with nonces, Trusted Types, HttpOnly cookies, and serving user uploads from a separate domain.

### Q15. What is CSRF and how do you prevent it? [M]

Cross-site request forgery: another site makes the user's browser send a state-changing request to your site with the user's cookies. Prevent with `SameSite=Lax` or `Strict` cookies, checking the `Origin` header on state-changing requests, CSRF tokens for defense in depth, and never changing state on GET.

### Q16. What is CORS? [M]

The same-origin policy stops scripts from reading responses from other origins. CORS lets a server allow specific origins to read its responses with headers like `Access-Control-Allow-Origin`; non-simple requests trigger a preflight `OPTIONS` request. Use exact origin allow-lists; never reflect any origin with credentials allowed. CORS protects browser users' data; it does not protect your API from non-browser clients — authentication and authorization do.

### Q17. Where should you store authentication tokens in a browser app? [M/S]

Prefer server-managed sessions in **HttpOnly, Secure, SameSite** cookies — JavaScript cannot read them, so XSS cannot steal them (though it can still make requests). Avoid storing long-lived tokens in localStorage. For SPAs talking to third-party APIs, use a backend-for-frontend that keeps tokens server-side, or short-lived access tokens in memory with refresh via an HttpOnly cookie.

### Q18. What is Content Security Policy? [M/S]

An HTTP header that tells the browser which sources of scripts, styles, images, frames and connections are allowed. A strict policy (`script-src 'nonce-…' 'strict-dynamic'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'`) blocks injected scripts even if XSS occurs, and `frame-ancestors` prevents clickjacking. Roll out with report-only mode first.

## Real-time data

### Q19. How would you keep data live in a frontend app? Compare polling, SSE and WebSockets. [M/S]

**Polling** (refetch every N seconds) is the simplest and most robust; with TanStack Query use `refetchInterval`, stop when the data is final, pause in hidden tabs, and back off. **Server-Sent Events** (`EventSource`) stream one-way events over a normal HTTP response, reconnect automatically and resume with `Last-Event-ID` — ideal for notifications, progress and AI streaming. **WebSockets** give a two-way, low-latency channel for chat, collaboration and games, but you must handle reconnection, heartbeats and message protocols yourself. Whichever you choose: one connection per tab, push events into the server-state cache (`setQueryData` or `invalidateQueries`) rather than separate component state, resync after reconnect, deduplicate by ID, and show connection status.

### Q20. What happens to live updates when the user's connection drops? [M/S]

Events sent while offline are lost unless you resync. Reconnect with exponential backoff and jitter, then catch up: SSE resumes from the last event ID; for WebSockets, fetch "everything after sequence N" over HTTP or simply invalidate the visible queries. Deduplicate events that arrive both live and in the catch-up, order by sequence number, and show "Reconnecting…" so users know data may be stale. For writes, queue them with idempotency keys and replay when online.


## What comes next

Chapter 5 turns knowledge into the two practical frontend rounds: coding exercises (utilities and components) and frontend system design.

!!! quiz "Quiz"
    1. LCP is 4.2 s; the LCP image starts downloading at 2.8 s. What is the likely cause and two fixes?
    2. Why does reading `offsetHeight` inside a loop that also changes styles cause poor performance?
    3. Explain how a strict CSP with nonces limits XSS damage.
    4. When would you choose SSE over WebSockets for live updates?
    5. A page scores 100 in Lighthouse but real users report a slow site. How can both be true?
