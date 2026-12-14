# Case Studies: E-commerce Product Page and Checkout, Plus Practice Problems

## Where we are

Chapters 6–8 covered interaction-heavy designs. E-commerce adds strict correctness: prices, stock and payments must be right, while product pages must load fast and rank in search. This final case study combines rendering per route (Chapter 2), data and caching (Chapter 3), cross-cutting concerns (Chapter 4) and idempotent writes, then gives practice problems to apply the full framework.

Ideas this chapter uses:

- **Integer minor units**: storing money as whole paise or cents to avoid floating-point errors (Book 00, Chapter 3).
- **Webhook**: an HTTP request a provider (such as a payment gateway) sends to your server when something happens, such as a payment succeeding.
- **Static vs dynamic data**: product descriptions rarely change and can be cached; price and stock change often and must be fresh.

## Part 1: Design an E-commerce Product Listing, Product Page and Checkout

### Requirements

**Functional:** browse categories with filters and sorting; search; product detail page (images, variants like size/color, price, stock, reviews, delivery estimate); cart; checkout with address, delivery option and payment.

**Non-functional:** SEO is critical for listing and product pages; very fast on mobile (conversion drops measurably with every extra second); traffic spikes (sales events — 10–50× normal); prices and stock must be correct at checkout; payments secure (PCI DSS scope minimized); accessible; multi-language and multi-currency.

### Rendering strategy per route

| Route | Strategy | Reason |
|---|---|---|
| Home, category landing | SSG/ISR + CDN | Same for most users; SEO; survives spikes |
| Listing with filters `/c/shoes?color=red&sort=price` | SSR with CDN caching of common filter combinations; client updates on filter change | SEO for main combinations; infinite variants |
| Product page `/p/red-runner-123` | ISR/cached static shell; **dynamic price/stock/delivery streamed or fetched client-side**; revalidate on product update via tags | Content rarely changes; price and stock change often and must be fresh |
| Cart, checkout | SSR, no caching, `noindex` | Personal, must be correct and secure |

This split — **static content, dynamic commerce data** — is the key insight: a sale traffic spike hits mostly CDN-cached pages, while only small, cheap API calls hit origin for price and stock.

### Product page component tree

```text
ProductPage (Server)
 ├─ Breadcrumbs (Server)
 ├─ Gallery (Client: swipe/zoom; first image server-rendered as LCP, priority)
 ├─ ProductInfo (Server: title, description, specs)
 ├─ BuyBox (Client island)
 │    ├─ VariantPicker (size/color — URL ?size=9&color=red)
 │    ├─ PriceAndStock (streamed/fetched fresh; short cache)
 │    ├─ DeliveryEstimate (pincode/ZIP input)
 │    └─ AddToCartButton (optimistic cart count)
 ├─ Suspense → Reviews (Server, streamed, paginated)
 └─ Suspense → Recommendations (lazy on viewport; failure hidden gracefully)
```

### Data and API notes

- Variant selection in the **URL** (shareable, SEO canonicalized to the base product).
- Price/stock endpoint tiny and fast: `GET /api/products/123/offer?variant=9-red&pincode=411001`.
- Money as **integer minor units** (paise/cents) with currency code; format with `Intl.NumberFormat`.
- Structured data (JSON-LD Product with offers and ratings) for rich search results.

### Cart design

- Guest carts in a cookie/localStorage ID linked to a server cart; merged into the user's cart on login.
- Cart count in header updates optimistically.
- **Server re-validates** everything at checkout: prices, stock, coupons, delivery availability. The client's numbers are only a preview.

### Checkout design

- Minimal steps; guest checkout; address autocomplete; autofill-friendly fields (`autocomplete="shipping street-address"`, etc.).
- **Payments**: use the payment provider's hosted fields/iframe or redirect (Stripe Elements, Razorpay Checkout, Adyen) so card data never touches your servers — reduces PCI scope. Support local methods (UPI in India, wallets).
- **Idempotency key per checkout attempt**: double-clicking "Pay" or a retry after a timeout must never charge twice or create two orders.
- Payment result confirmed by the **server via provider webhooks**, not by the client redirect alone (the user may close the tab).
- State machine: `cart → address → delivery → payment_pending → (paid | failed | cancelled)`; the UI reflects the server's order state, polling or via SSE while pending.
- Security: CSP restricting scripts on checkout pages; no third-party marketing scripts on payment steps; SameSite cookies + CSRF protection.

### Performance targets and tactics

- LCP image (main product photo) preloaded with `fetchpriority="high"`, responsive sizes, AVIF.
- JS budget small on product pages: gallery, buy box and cart are the only islands.
- Fonts: one variable font, `font-display: swap`, preloaded.
- Third-party scripts (analytics, A/B testing, chat) deferred; A/B test variants decided at the edge to avoid flicker.

### Handling flash sales

- Static pages on CDN absorb traffic; stock/price APIs cached for a few seconds with stale-while-revalidate.
- Virtual waiting room / queue for extreme events.
- Graceful degradation: hide recommendations and reviews under load; keep the buy path alive.
- "Only 3 left" stock indicators are hints; the authoritative check is at order placement (Book 06 covers inventory reservation).

---

!!! challenge "Checkpoint: a product page plan"
    Write the RADIO outline for a product page: requirements with performance budgets, which parts are static and cached versus fetched fresh, the data model, the add-to-cart API including errors, and three optimisations. You are ready to continue if price and stock can never be shown from a cache older than your stated freshness limit.

## Part 2: Practice problems (apply the framework yourself)

For each, write requirements, architecture diagram, data model, API, and three deep dives. Hints indicate what interviewers usually want discussed.

| Problem | Key deep dives (hints) |
|---|---|
| **Image carousel / gallery component** | Accessibility (buttons, announcements, pause autoplay), lazy loading neighbors, swipe gestures, responsive images, reduced motion |
| **Data table / spreadsheet grid** | Virtualization in two dimensions, sticky headers/columns, sorting/filtering on server vs client, keyboard grid navigation (`role="grid"`), cell editing, large dataset streaming |
| **Video streaming player (like YouTube)** | Adaptive bitrate (HLS/DASH, MSE), buffering strategy, captions, keyboard controls, picture-in-picture, analytics of watch time, preloading next video, DRM basics |
| **Photo sharing app (like Instagram) web** | Image upload pipeline (client resize, pre-signed URLs), grid virtualization, filters with canvas/WebGL, offline drafts |
| **Email client (like Gmail)** | Huge mailbox lists, threading, offline sync with IndexedDB, search, keyboard shortcuts, safe HTML email rendering (sandboxed iframe + sanitization) |
| **Travel booking (flights/hotels search)** | Long-running search with streaming results, filters in URL, price changes and holds, maps integration, time zones |
| **Kanban board (like Trello/Jira)** | Drag and drop (accessible alternative with keyboard), optimistic reordering with fractional indexing, real-time multi-user updates, conflict handling |
| **Food delivery live order tracking** | Real-time location updates (SSE/WebSocket), map rendering performance, battery and data use on mobile, order state machine |
| **Analytics dashboard** | Many charts, data aggregation on server, lazy-rendering off-screen charts, Web Workers for transforms, export, permissions, time ranges in URL |
| **Notification system / toasts** | Queueing, priority, deduplication, accessibility (live regions, focus not stolen), persistence, cross-tab sync |
| **Poll / voting widget embedded on other sites** | Embeddable script or iframe, isolation (Shadow DOM), CSP compatibility, rate-limiting and abuse, tiny bundle size |
| **AI chat assistant UI** | Token streaming (SSE), cancel generation, markdown rendering safely, code blocks, conversation history, retry/edit message branches, tool-call progress UI (Book 10) |

!!! tip "How to practice"
    Time yourself for 45 minutes per problem. Speak out loud or write as if explaining to an interviewer. Afterwards, compare with real products: open their DevTools Network tab and see what they actually do (pagination style, WebSocket vs SSE, image formats, caching headers). This is one of the best ways to learn real-world frontend architecture.

## What comes next

Book 03 is complete. You can design frontend systems end to end. The next book goes deep into one quality that every design here depended on: performance. Book 04 covers how browsers render, Core Web Vitals, loading, JavaScript cost, caching and a performance culture, with measurements in a real browser.

!!! summary "Book 03 summary"
    You have a repeatable framework (RADIO) for frontend system design, know how to choose rendering strategies and application architecture, design data flow, APIs, caching, real-time and offline behavior, and address performance, accessibility, internationalization, security and observability. You have seen full designs of an autocomplete, a news feed, a chat app, a collaborative editor and an e-commerce site. Next: **Book 04 — Web Performance Engineering.**

!!! quiz "Quiz"
    1. The product page is statically generated, but stock changes every minute. How do you show correct stock without giving up static HTML?
    2. Why must the server recompute the order total even though the client showed it?
    3. The payment provider redirects the user back to your site with `?status=success`. Why must you not mark the order as paid based on that, and what should you use?
    4. A user double-clicks "Place order" and the network is slow. How is a duplicate order prevented end to end?
    5. In the practice problem "video streaming player", name two deep-dive topics you would choose and why.
