# Loading Performance: Network, Resources, Images and Fonts

## Where we are

Chapter 2 showed how to measure loading with LCP. This chapter is about improving it: making the server respond quickly, compressing and prioritising resources, loading JavaScript and CSS without blocking, and handling images and fonts, which are usually the largest and latest bytes on a page.

Ideas this chapter uses:

- **TTFB (time to first byte)**: the time from starting navigation until the first byte of HTML arrives (Book 00, Chapter 7).
- **Compression**: shrinking text with gzip or Brotli before sending (Book 00, Chapter 3).
- **Preload scanner**: a browser component that looks ahead in the HTML for resources to download early, even while parsing is blocked.

## First principle: fewer bytes, fewer round trips, right priority, right time

Every loading optimization does one of four things:

1. **Send fewer bytes** (compress, minify, smaller images, less JS).
2. **Need fewer round trips** (reuse connections, avoid chains, CDNs near users).
3. **Load the important things first** (priorities, preload, defer the rest).
4. **Do not load what is not needed yet** (lazy loading, code splitting).

## Server response time (TTFB)

The HTML is the first critical resource; nothing starts before it.

- **Serve from a CDN** or cache rendered HTML where possible (static/ISR pages).
- **Avoid redirects** (`http → https → www → /en/` can cost several round trips). Link to final URLs.
- **Stream HTML**: send the `<head>` immediately so the browser starts downloading CSS/JS while the server renders the body (streaming SSR).
- **103 Early Hints**: the server sends `Link: </app.css>; rel=preload` hints before the final response is ready.
- **Optimize server rendering**: parallel data fetching, caching, fast database queries (Book 07).

## Compression and protocols

- **Brotli** (`br`) compresses text 15–25% better than gzip; use it for HTML, CSS, JS, JSON, SVG. Precompress static assets at build time at the highest level. **Zstandard** (`zstd`) is now supported in major browsers too.
- Do **not** compress already-compressed formats (JPEG, PNG, WebP, AVIF, WOFF2, MP4).
- **HTTP/2** multiplexes many requests over one connection; **HTTP/3** (QUIC over UDP) avoids TCP head-of-line blocking and handles lossy mobile networks and network switches better. Enable both at your CDN.
- **Minimize origins**: each new domain needs DNS + TCP + TLS. Self-host critical third-party assets (fonts) when possible.

## Resource hints and priorities

```html
<!-- Start connecting early to an origin you will definitely use soon -->
<link rel="preconnect" href="https://images.example-cdn.com" crossorigin>

<!-- Fetch a critical resource the preload scanner cannot discover early -->
<link rel="preload" href="/fonts/inter-var.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/hero.avif" as="image" fetchpriority="high">

<!-- Fetch a resource likely needed for the NEXT navigation, at low priority -->
<link rel="prefetch" href="/checkout.js">

<!-- Speculation Rules: prefetch or fully prerender likely next pages (Chromium) -->
<script type="speculationrules">
{ "prerender": [{ "where": { "href_matches": "/products/*" }, "eagerness": "moderate" }] }
</script>
```

| Hint | Use for | Caution |
|---|---|---|
| `preconnect` | 1–3 critical third-party origins | Too many waste connections |
| `dns-prefetch` | Less critical origins | Cheap |
| `preload` | Late-discovered critical resources (LCP image, fonts, critical scripts) | Preloading too much competes with truly critical resources |
| `modulepreload` | ES module dependencies | — |
| `prefetch` | Next-page resources | Wasted bytes if not used |
| Speculation rules prerender | Instant next navigation | Server load; analytics must handle prerendered pages |

**`fetchpriority`** (`high`/`low`/`auto`) adjusts priority: `high` on the LCP image; `low` on below-the-fold carousel images or non-critical fetches.

!!! challenge "Checkpoint: fix one resource priority"
    On a page you control, find the LCP element in DevTools, then make sure it is discoverable in the HTML and has the right priority (`fetchpriority="high"`, preload if needed, no `loading="lazy"` on it). You are ready to continue if the LCP resource starts downloading within the first round trips in the waterfall and LCP improves in a throttled test.

## JavaScript loading

- `defer` for app scripts (or `type="module"`); `async` only for independent scripts.
- **Code-split** by route and by feature; lazy-load what is not needed for the first view.
- **Do not ship JS for static content** (Server Components, islands).
- **Third-party scripts** are the most common cause of slow sites: analytics, tag managers, chat widgets, A/B testing, ads, social embeds. For each: is it needed? Can it load after interaction or idle? Can it run in a web worker (Partytown)? Use **facades** for heavy embeds (show a static YouTube thumbnail; load the real player on click).

## CSS loading

- Keep CSS small; remove unused CSS (Tailwind generates only used classes; check Coverage).
- Inline **critical CSS** for the above-the-fold content on landing pages; load the rest normally.
- Avoid `@import` in CSS (creates request chains).
- Split CSS per route where your framework supports it.

## Images: usually the largest bytes

### Format

| Format | Use |
|---|---|
| **AVIF** | Best compression for photos (often 50% smaller than JPEG); widely supported now |
| **WebP** | Great fallback; supported everywhere |
| **JPEG** | Universal fallback for photos |
| **PNG** | Lossless images with transparency where needed (prefer WebP/AVIF) |
| **SVG** | Icons, logos, illustrations (vector, tiny, sharp at any size) |
| **GIF** | Avoid — use video (MP4/WebM) for animations: often 90% smaller |

### Size and responsiveness

Never send more pixels than the device displays. Use `srcset` + `sizes` (Book 01) and an **image CDN** (Cloudinary, imgix, Cloudflare Images, Next.js Image, or your own with `sharp`) that resizes, converts format, and caches on the fly:

```html
<img src="https://img.example.com/red-runner.jpg?w=800&format=auto"
     srcset="https://img.example.com/red-runner.jpg?w=400&format=auto 400w,
             https://img.example.com/red-runner.jpg?w=800&format=auto 800w,
             https://img.example.com/red-runner.jpg?w=1200&format=auto 1200w"
     sizes="(min-width: 1024px) 600px, 100vw"
     width="1200" height="1200" alt="Red Runner shoe, side view"
     fetchpriority="high">
```

### Loading behavior

- LCP image: **never lazy**, `fetchpriority="high"`, discoverable in the HTML (not set by JS), optionally preloaded.
- Below-the-fold images: `loading="lazy"` and `decoding="async"`.
- Always set `width`/`height` (or CSS `aspect-ratio`) to prevent layout shift.
- Placeholders: dominant color, blurred tiny image (LQIP), or blurhash for perceived speed.

## Fonts

Web fonts can block text rendering (invisible text) or cause layout shifts when they swap.

```css
@font-face {
  font-family: "Inter";
  src: url("/fonts/inter-latin-var.woff2") format("woff2");
  font-weight: 100 900;
  font-display: swap;                 /* show fallback text immediately */
  unicode-range: U+0000-00FF, U+0131, U+0152-0153;   /* only download for these characters */
}

/* Make the fallback font match the web font's metrics to reduce CLS on swap */
@font-face {
  font-family: "Inter Fallback";
  src: local("Arial");
  size-adjust: 107%; ascent-override: 90%; descent-override: 22%; line-gap-override: 0%;
}
body { font-family: "Inter", "Inter Fallback", system-ui, sans-serif; }
```

Checklist: WOFF2 only; **self-host** (no extra origin); **subset** to the scripts you need; use **variable fonts** (one file for all weights); preload only the 1–2 fonts used above the fold; consider the **system font stack** for maximum speed. Frameworks (`next/font`) automate fallback metric matching.

## Video

- `preload="none"` or `"metadata"` for videos not immediately played; poster images.
- Adaptive streaming (HLS/DASH) for longer videos, served by a video platform/CDN.
- Autoplaying background videos: muted, `playsinline`, small, paused when off-screen, and skipped when `prefers-reduced-motion` or Save-Data is on.

## Adapting to the user's conditions

```javascript
const conn = navigator.connection;
const lite = conn?.saveData || ["slow-2g", "2g"].includes(conn?.effectiveType);
if (!lite) import("./heavy-carousel.js");
```

Respect the `Save-Data` header on the server too (send lighter images). Provide a good experience on slow networks rather than only fast ones.

## What comes next

Loading gets bytes to the device. On many sites, the bigger problem is what happens next: too much JavaScript running on the main thread, delaying rendering and responses to input. Chapter 4 covers JavaScript and main-thread performance.

!!! summary "Chapter summary"
    - Fast TTFB: CDN, caching, no redirects, streaming, Early Hints.
    - Brotli/zstd for text; HTTP/2 and HTTP/3; fewer origins.
    - Use preconnect, preload, fetchpriority and speculation rules deliberately.
    - Defer and split JS; control third-party scripts with facades and delayed loading.
    - Images: AVIF/WebP, responsive sizes via an image CDN, never lazy-load the LCP image, always reserve space.
    - Fonts: WOFF2, self-hosted, subset, variable, `font-display: swap`, metric-matched fallbacks.

!!! exercise "Exercises"
    1. Take a page with a large hero image. Measure LCP, then apply AVIF, responsive sizes, `fetchpriority="high"` and measure again.
    2. Replace an embedded YouTube iframe with a click-to-load facade and compare total bytes and TBT.
    3. Configure self-hosted fonts with metric-adjusted fallbacks and compare CLS before and after.

!!! quiz "Quiz"
    1. A hero image uses `loading="lazy"`. Why does that hurt LCP?
    2. A 120 KB JavaScript file compresses to about 35 KB with Brotli. Which number matters for download time, and which for parse and execution time?
    3. You use a web font for headings and see invisible text for 2 seconds on slow networks. Which CSS setting causes or fixes this, and what new problem can the fix introduce?
    4. When is `preconnect` useful, and why should you not preconnect to ten origins?
    5. A 2400×1600 photo is displayed at 400×267 CSS pixels on phones. What do you serve instead, and how does the browser choose?
