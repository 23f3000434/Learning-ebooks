# Caching at Every Layer

## Where we are

Chapters 3 and 4 made the first visit faster. This chapter makes every repeated request faster or unnecessary by caching: in the browser's HTTP cache, at the CDN, in service workers, in the back/forward cache and in application data caches. It builds on HTTP caching headers from Book 00, Chapter 6, and on server-state caches from Book 02, Chapter 3.

Ideas this chapter uses:

- **Freshness**: how long a cached copy may be used without asking the server (`max-age`).
- **Validation**: asking the server whether a cached copy is still current, using `ETag` / `If-None-Match`, which returns `304 Not Modified` if unchanged.
- **Content hashing**: putting a hash of the file content in its name so that a new version always gets a new URL (Book 01, Chapter 10).

## The problem

The fastest request is one that never reaches your server — or never leaves the user's device. Caching is the single most powerful performance tool, and also a famous source of bugs ("there are only two hard things in computer science: cache invalidation and naming things").

## First principle: a cache trades freshness for speed

Every cache answers two questions:

1. **How long can a copy be used without asking?** (freshness)
2. **How do we check or replace a copy that might be outdated?** (validation and invalidation)

Get these right per resource type and caching becomes safe.

## The layers

```text
 Browser memory cache ─► Browser HTTP (disk) cache ─► Service worker cache
        │
        ▼
 CDN edge cache (near the user) ─► CDN shield / regional cache
        │
        ▼
 Reverse proxy cache (Nginx, Varnish) ─► Application cache (Redis) ─► Database
```

Frontend engineers control most of this through **HTTP headers**.

## HTTP caching headers

### Cache-Control

```http
Cache-Control: public, max-age=31536000, immutable
```

| Directive | Meaning |
|---|---|
| `max-age=N` | Fresh for N seconds in any cache |
| `s-maxage=N` | Fresh for N seconds in **shared** caches (CDN), overrides max-age there |
| `public` | Any cache may store it (even if the request had auth) |
| `private` | Only the user's browser may store it (personalized content) |
| `no-cache` | May store, but **must revalidate** with the server before each use |
| `no-store` | Never store anywhere (sensitive data: banking, checkout responses) |
| `immutable` | Will never change during its freshness; do not revalidate even on reload |
| `stale-while-revalidate=N` | After expiry, serve the stale copy for up to N seconds while fetching a fresh one in the background |
| `stale-if-error=N` | Serve stale if the origin is failing |
| `must-revalidate` | Once stale, never serve without successful revalidation |

### Validation: ETag and Last-Modified

When a cached copy is stale (or `no-cache`), the browser asks the server "has it changed?":

```http
# First response
200 OK
ETag: "a1b2c3"
Cache-Control: no-cache

# Next request
GET /api/config
If-None-Match: "a1b2c3"

# If unchanged
304 Not Modified          ← no body sent; saves bandwidth (but still one round trip)
```

### Vary

`Vary: Accept-Encoding` (or `Accept-Language`, `Cookie`) tells caches the response differs by that request header, so they store separate copies. Be careful: `Vary: Cookie` effectively disables CDN caching.

## The standard recipe for web apps

| Resource | Header | Why |
|---|---|---|
| **Hashed static assets** (`app.3f9a2c.js`, `logo.81bd.svg`, fonts) | `public, max-age=31536000, immutable` | Content change → new filename → no invalidation needed ("cache busting") |
| **HTML documents** | `no-cache` (browser) with CDN `s-maxage` + `stale-while-revalidate` for public pages; `private, no-cache` for personalized | HTML references the current hashed assets; must stay fresh |
| **Public API data** (product catalog) | `public, max-age=60, stale-while-revalidate=300` | Short freshness, instant responses |
| **Personalized API data** | `private, no-cache` or `no-store` | Never cached in shared caches |
| **Sensitive data** (payment, health) | `no-store` | Never persisted |
| **Images via image CDN** | Long max-age with versioned URLs | Large bytes, rarely change |

!!! danger "Never cache personalized pages publicly"
    If a CDN caches a page containing one user's name, cart or account details with `public`, other users will receive it. This has caused real data leaks. Personalized responses must be `private` (or `no-store`), and CDN rules must bypass caching when a session cookie is present unless you are sure.

!!! challenge "Checkpoint: verify your cache headers"
    Use `curl -I` on your site's HTML, a hashed JavaScript file and an API response. Write down each `Cache-Control` value and decide whether it is correct. You are ready to continue if hashed assets are cached for a long time with `immutable`, HTML is revalidated, and personalised API responses are `private` or `no-store`.

## CDN caching

A **CDN** (Content Delivery Network — Cloudflare, Fastly, Akamai, CloudFront, Vercel/Netlify edge) stores copies in hundreds of locations near users.

- **Cache key**: what makes two requests "the same" (URL, query string, some headers). Normalize it: ignore tracking params (`utm_*`), sort query params; otherwise every unique URL is a cache miss.
- **Hit ratio**: the percentage served from the edge. Monitor it.
- **Purge / invalidation**: by URL, by prefix, or by **cache tag / surrogate key** (tag responses `Cache-Tag: product-123`, purge the tag when the product changes). Tag-based purging is how ISR/on-demand revalidation works at scale.
- **Origin shield**: an intermediate cache layer protecting the origin from many edges missing at the same time.
- **Request collapsing**: many simultaneous misses for the same URL send only one request to origin (protects against "thundering herds").

## Service worker caching strategies

A service worker can implement custom strategies per request type (usually with **Workbox**):

| Strategy | Behavior | Use for |
|---|---|---|
| **Cache first** | Serve from cache; network only if missing | Hashed static assets, fonts |
| **Network first** | Try network; fall back to cache when offline/slow (with timeout) | HTML pages, frequently changing API data |
| **Stale-while-revalidate** | Serve cache immediately, update cache in background | Avatars, non-critical API data, CSS/JS without hashes |
| **Network only** | Never cache | Payments, analytics, auth |
| **Cache only** | Only cache (precached at install) | App shell in offline-first apps |

Precache the **app shell** at install for instant repeat loads. Version caches and delete old ones at activation. Beware of serving outdated app versions forever — implement an update flow ("New version available — Reload").

## Back/forward cache (bfcache)

Browsers can keep a complete snapshot of a page in memory when the user navigates away, making Back/Forward **instant**. Pages become ineligible if they use `unload` handlers, `Cache-Control: no-store` on the document (in some browsers), open connections that are not closed, and other reasons. Check DevTools → Application → Back/forward cache. Use `pagehide`/`pageshow` instead of `unload`, and refresh stale data on `pageshow` when `event.persisted` is true.

## Application-level client caches

- **Query caches** (TanStack Query, SWR, Apollo): in-memory, keyed, with stale times (Book 02).
- **Persisted caches** in IndexedDB for instant startup of app-like experiences (restore cache, then revalidate).
- **Memoization** of expensive computed results.

## Cache invalidation strategies

1. **Content-addressed names** (hashes) — no invalidation needed. Best when possible.
2. **Short TTL + stale-while-revalidate** — tolerate brief staleness for big speed gains.
3. **Event-driven purge** — when data changes, purge by tag (CDN) / invalidate keys (client).
4. **Versioned keys** — bump a version in the key (`/api/v2/config?v=17`) to switch all clients at once.

Choose per data type based on how much staleness is acceptable: a product description can be minutes old; a stock count shown at checkout must be verified live.

## What comes next

Caching, loading and JavaScript work make pages appear and respond quickly. The remaining qualities are smooth rendering and stable layout, and keeping all of this from regressing as a team keeps shipping. Chapter 6 covers rendering performance, CLS and building a performance culture.

!!! summary "Chapter summary"
    - Caches trade freshness for speed; define freshness and invalidation per resource.
    - Hashed assets: one-year `immutable`. HTML: revalidate. Personalized: `private`. Sensitive: `no-store`.
    - ETags make revalidation cheap (304). `stale-while-revalidate` gives instant responses.
    - CDNs: normalize cache keys, use tag-based purging, shields and collapsing; never cache personalized data publicly.
    - Service workers implement cache-first, network-first, SWR strategies; plan the update flow.
    - Keep pages bfcache-eligible for instant back navigation.

!!! exercise "Exercises"
    1. Inspect the response headers of a big website's JS, HTML and API requests. Explain each Cache-Control choice.
    2. Configure Nginx or your host to serve hashed assets with immutable caching and HTML with `no-cache`; verify 304s on reload.
    3. Check a page's bfcache eligibility in DevTools and fix one blocker.

!!! quiz "Quiz"
    1. A CDN caches an API response containing user A's account details and serves it to user B. Which header mistake caused it, and what should the header be?
    2. What does `Cache-Control: max-age=60, stale-while-revalidate=600` do for a request at 30 s, 300 s and 900 s after caching?
    3. Why is purging the CDN cache on every deploy usually unnecessary for hashed assets?
    4. The back button reloads a page instead of restoring it instantly. Name two things that make a page ineligible for the bfcache.
    5. A product's price is cached in three layers: CDN (5 min), TanStack Query (staleTime 1 min) and a Redis cache on the server (10 min). What is the worst-case staleness, and how would you reduce it?
