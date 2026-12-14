# Cross-Cutting Concerns: Performance, Accessibility, i18n, Security, Observability

## Where we are

Chapters 1–3 designed rendering, architecture and data. This chapter covers the qualities that every feature must have and that interviewers and users notice when they are missing: performance budgets, accessibility (Book 02, Chapter 8), internationalisation, frontend security and observability of real user experience. Book 04 and Book 09 go deeper into performance and security.

Ideas this chapter uses:

- **Core Web Vitals**: LCP (loading), INP (responsiveness) and CLS (visual stability), measured on real users (Book 00, Chapter 7).
- **XSS and CSRF**: injecting script into a page, and tricking a browser into sending an authenticated request from another site (Book 00, Chapter 6; Book 01, Chapter 7).
- **Source map**: a file that maps minified production code back to original source lines, used to read production stack traces.

These topics apply to every design. In an interview, raising the relevant ones without being asked is a strong senior signal. In real products, they decide whether users can actually use what you built.

## Performance design

Book 04 is a full book on performance. In a design discussion, cover these levels briefly and go deep where the product needs it:

| Level | Key techniques |
|---|---|
| **Network** | CDN for static assets; HTTP/2–3; Brotli; long-lived immutable caching of hashed assets; preconnect to critical origins; small API payloads |
| **Initial load** | Right rendering strategy; route code splitting; critical CSS inline; preload LCP image and key fonts; defer third-party scripts; performance budgets |
| **Images & media** | Responsive `srcset`/`sizes`; AVIF/WebP; lazy-load below the fold; explicit dimensions; image CDN; adaptive video streaming (HLS/DASH) |
| **Runtime** | Virtualize long lists; avoid long tasks (split work, `scheduler.yield()`, workers); transitions for heavy updates; animate transform/opacity only |
| **Perceived** | Skeletons; optimistic updates; prefetch on hover/viewport; instant navigation from cache |

Set **budgets** in the requirements phase: e.g., "LCP < 2.5 s and INP < 200 ms at the 75th percentile on mid-range Android over 4G; initial JS < 170 KB compressed."

## Accessibility by design

Accessibility is not a final checklist; it shapes component architecture:

- **Semantic structure**: landmarks (`header`, `nav`, `main`), heading hierarchy, real buttons and links.
- **Keyboard model** for every custom widget (follow WAI-ARIA Authoring Practices): what Tab, arrows, Enter, Esc do.
- **Focus management**: move focus into dialogs and back to the trigger on close; after route changes, move focus to the new page's heading and announce the title; after deleting an item, move focus to a sensible neighbor.
- **Live regions** (`aria-live`) for dynamic updates: new chat messages, search result counts, toasts, form errors.
- **Infinite scroll** problems: keyboard users cannot reach the footer; provide a "Load more" button alternative or keep the footer elsewhere; announce new items.
- **Motion and media**: respect `prefers-reduced-motion`; captions; no autoplay with sound.
- **Color and zoom**: contrast tokens; layouts that survive 200% zoom and 400% reflow (320px wide).
- **Process**: accessible design system primitives, automated checks (axe) in CI, manual screen reader testing for key flows.

## Internationalization (i18n) and localization (l10n)

**i18n** is making the app *able* to support many locales; **l10n** is translating and adapting for a specific locale.

Design decisions:

- **Message catalogs** with keys and ICU message format for plurals and gender:

```json
{ "cart.items": "{count, plural, =0 {Your cart is empty} one {# item} other {# items}}" }
```

- **Loading translations**: split per locale and per route; do not ship all languages to everyone. Server-render in the user's locale.
- **Locale detection**: explicit user choice (saved) > URL (`/fr/...`, best for SEO with `hreflang`) > `Accept-Language` header.
- **Formatting**: `Intl` for numbers, currencies, dates, relative times, lists; time zones handled at display time.
- **Right-to-left** (Arabic, Hebrew, Urdu): `dir="rtl"`; CSS logical properties (`margin-inline-start`) everywhere; mirror directional icons.
- **Text expansion**: German and Finnish strings are often 30–40% longer than English; never design fixed-width text containers.
- **Never concatenate** translated fragments ("You have " + n + " messages") — word order differs between languages.
- **Fonts and scripts**: Devanagari, Chinese, Japanese need appropriate font stacks and line-height.

!!! challenge "Checkpoint: a cross-cutting checklist"
    Write a one-page checklist for a new feature covering a performance budget (with numbers), keyboard and screen reader behaviour, translation and formatting, security risks and the events you will log. Apply it to a feature you know. You are ready to continue if every item can be verified by a test or a measurement.

## Security on the frontend

The frontend cannot protect secrets or enforce authorization — the server must. But the frontend can create or prevent many vulnerabilities (Book 09 goes deep):

| Threat | Frontend design response |
|---|---|
| **XSS** (injected scripts) | Framework escaping by default; never `dangerouslySetInnerHTML`/`innerHTML` with user content unless sanitized (DOMPurify); **Content Security Policy** with nonces; Trusted Types |
| **Token theft** | Session in **HttpOnly, Secure, SameSite** cookies, not localStorage |
| **CSRF** | SameSite cookies + CSRF tokens or checking `Origin` for state-changing requests |
| **Clickjacking** | `frame-ancestors 'none'` in CSP (or `X-Frame-Options: DENY`) |
| **Third-party scripts** | Minimize; load with Subresource Integrity (SRI) when from CDNs; sandbox iframes; isolate tag managers |
| **Open redirects** | Validate `?returnTo=` against an allowlist of internal paths |
| **Sensitive data exposure** | Never put secrets in bundles or env vars with public prefixes; avoid logging PII to analytics; clear data on logout |
| **Supply chain** | Lock files, dependency review, automated updates, minimal dependencies |

## Observability: knowing what users experience

You cannot fix what you cannot see. Design for:

- **Real User Monitoring (RUM)**: collect Core Web Vitals (LCP, INP, CLS) and custom timings from real users (`web-vitals` library → analytics backend), segmented by device, country, route and release.
- **Error tracking**: catch errors (error boundaries, `window.onerror`, `unhandledrejection`) and send them with context (release version, route, user agent, breadcrumbs of recent actions) to Sentry or similar. Upload source maps privately.
- **Product analytics**: events for key funnels (view → add to cart → checkout → purchase). Define an event schema; respect consent (GDPR / India's DPDP Act).
- **Logging from the client**: batch and send with `sendBeacon` on `visibilitychange`; sample high-volume events.
- **Session replay** (with privacy masking) for debugging confusing user reports.
- **Release correlation**: tag all telemetry with the deployed version to spot regressions immediately and roll back.

## Reliability patterns on the client

- **Error boundaries** around independent widgets so one failure does not blank the page.
- **Timeouts** on every request; **retries** with backoff for idempotent requests.
- **Circuit breaker** idea on the client: if a non-critical service (recommendations) keeps failing, stop calling it for a while and hide the widget.
- **Graceful degradation**: core flows work even if enhancements (chat widget, personalization) fail.
- **Version skew**: after a deploy, users with old tabs may request chunks that no longer exist. Keep old assets available for a while, detect chunk load errors and prompt a reload, and keep APIs backward compatible.

## What comes next

So far the designs assumed one team owns one frontend. Large organisations have dozens of teams working on the same product. Chapter 5 covers micro-frontends and the other ways to organise frontends at that scale.

!!! summary "Chapter summary"
    - Raise performance budgets, accessibility, i18n, security and observability proactively.
    - Accessibility shapes component design: semantics, keyboard models, focus management, live regions.
    - i18n: ICU messages, per-locale loading, Intl formatting, RTL with logical properties, no string concatenation.
    - Frontend security: prevent XSS, keep tokens out of JS, CSP, careful third parties.
    - Observability: RUM with Web Vitals, error tracking with source maps, analytics with consent, release tagging.
    - Reliability: boundaries, timeouts, retries, graceful degradation, handling version skew.

!!! quiz "Quiz"
    1. A product name is shown as `"Added " + count + " items to cart"`. Why does this break in other languages, and what is the correct approach?
    2. Your CSP is `script-src 'self'`. A marketing team adds a tag manager script from another domain. What happens, and how should it be handled?
    3. A production error shows `TypeError at a.js:1:48213`. What do you need to turn this into a useful stack trace, and why should it not be public?
    4. Which Web Vital would a slow "Add to cart" click handler hurt, and how would you see it in RUM data?
    5. After a deploy, users with old tabs open get errors when loading new chunks. What is this problem called and how do you handle it?
