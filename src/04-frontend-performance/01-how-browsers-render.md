# How Browsers Turn Bytes Into Pixels

## Where we are

Book 03 designed frontend systems and named performance as a requirement in every design. This book explains performance from the browser's side, so that budgets like "LCP under 2.5 s" become things you can achieve and verify. Book 00, Chapter 7 gave a first tour of the page-load pipeline; this chapter goes through each step in detail, because every later optimisation shortens one of them.

How this book is built:

- Chapter 1: the rendering pipeline and the main thread.
- Chapter 2: measuring what users experience (Core Web Vitals, lab and field).
- Chapters 3–5: the three big levers: loading, JavaScript cost and caching.
- Chapter 6: rendering smoothness, layout stability and a performance culture.
- Chapter 7: each technique measured in a real browser.

Ideas this chapter uses:

- **Round trip**: one message to the server and back; each new connection and dependent request costs at least one (Book 00, Chapter 4).
- **DOM and CSSOM**: the trees the browser builds from HTML and CSS (Book 00, Chapter 7; Book 01, Chapters 1–2).
- **Frame**: one image drawn on screen; at 60 frames per second each frame has about 16.7 ms.

## The problem

"The page is slow." Slow *where*? Downloading? Parsing JavaScript? Calculating layout? Painting? You cannot fix performance until you know exactly what the browser is doing. This chapter explains the full pipeline, so every later optimization makes sense.

## First principle: performance is about the user's perception of time

Users do not care about your server's response time or your bundle size directly. They care about three questions:

1. **Is it happening?** (Did something appear quickly?)
2. **Is it useful?** (Can I see the main content?)
3. **Is it usable?** (Does it respond when I tap? Does it stay stable?)

Every metric and technique in this book maps to one of these.

## Step 1: Navigation and the network

When the user opens `https://shop.example.com/p/red-runner`:

```text
DNS lookup ─► TCP connect ─► TLS handshake ─► HTTP request ─► server think time ─► response bytes
   (Book 00)     1 RTT          1 RTT (TLS 1.3)     │                                  │
                                                    └──── Time To First Byte (TTFB) ───┘
```

On a mobile network with 100 ms round-trip time, the connection setup alone can cost 300+ ms before the first byte of HTML. That is why **reducing round trips** (reusing connections, HTTP/2 and HTTP/3, CDNs close to users, preconnect) matters so much.

## Step 2: Parsing HTML and building the DOM

The browser parses HTML **incrementally** as bytes arrive and builds the DOM. While parsing, it discovers resources:

- `<link rel="stylesheet">` → download CSS. **CSS is render-blocking**: the browser will not paint until it has the CSS (to avoid a flash of unstyled content).
- `<script src>` without `defer`/`async` → **parser-blocking**: parsing stops until the script downloads and runs (because the script might call `document.write` or change the DOM).
- `<img>`, fonts, etc. → downloaded in parallel at various priorities.

The **preload scanner** is a secondary parser that looks ahead in the HTML to start downloading resources early, even when the main parser is blocked. Resources hidden from it (injected by JS, CSS background images, lazy-loaded via JS) are discovered late.

## Step 3: CSS → CSSOM

CSS is parsed into the **CSSOM** (CSS Object Model). The browser needs the complete CSSOM before rendering because later rules can override earlier ones.

## Step 4: Render tree, style, layout, paint, composite

```text
 DOM ─┐
      ├─► Style (compute final styles for each element)
 CSSOM┘        │
               ▼
            Layout (a.k.a. reflow): compute size and position of every box
               │
               ▼
            Paint: record drawing commands (text, colors, borders, images) into layers
               │
               ▼
            Composite: GPU combines layers into the final image on screen
```

| Stage | Triggered by changing | Cost |
|---|---|---|
| **Style** | classes, selectors matching | Moderate (scales with DOM size and selector complexity) |
| **Layout** | `width`, `height`, `margin`, `top`, font size, adding/removing elements, text changes | **Expensive**: can affect the whole page |
| **Paint** | `color`, `background`, `box-shadow`, `border-radius` | Moderate |
| **Composite** | `transform`, `opacity` (on promoted layers) | **Cheap**: GPU only, can run off the main thread |

This table is why the rule "**animate only transform and opacity**" exists.

!!! challenge "Checkpoint: record a page load"
    Open DevTools → Performance, enable 4× CPU throttling and "Fast 4G", and record a reload of a news site. Find: the HTML download, the first CSS file, the first long task, and the first paint. You are ready to continue if you can say which of them delayed first paint the most and why.

## The critical rendering path

The **critical rendering path** is the minimum work needed for the first paint: HTML + render-blocking CSS + parser-blocking JS. Optimizing it means:

1. **Fewer critical resources** (inline critical CSS, defer non-critical JS).
2. **Fewer critical bytes** (minify, compress, remove unused CSS).
3. **Fewer round trips** (avoid chains: HTML → CSS → `@import` another CSS → font).

```html
<head>
  <!-- Good: one small CSS file, deferred scripts, early hints for key resources -->
  <link rel="preconnect" href="https://cdn.example.com">
  <link rel="preload" as="image" href="/hero-800.avif" fetchpriority="high">
  <style>/* small critical CSS for above-the-fold content */</style>
  <link rel="stylesheet" href="/app.css">
  <script src="/app.js" defer></script>
</head>
```

## The main thread: the single biggest bottleneck

The browser's **main thread** does: HTML parsing, style, layout, paint recording, **running all your JavaScript**, and handling user input. If JavaScript runs for 300 ms, nothing else happens for 300 ms: no rendering, no response to taps.

A **long task** is any task taking more than **50 ms** on the main thread. Long tasks cause:

- Slow loading (hydration and app startup are big long tasks).
- Slow interaction response (INP).
- Janky scrolling and animations.

!!! simple "In simple words"
    The main thread is a single cashier at a shop. Your JavaScript, layout, painting and every user tap all wait in the same queue. If one customer (a long task) takes forever, everyone waits. Performance work is mostly about keeping each customer quick.

## Frames and 60 fps

Screens refresh 60 times per second (some 90–120). That gives about **16.7 ms per frame** (8 ms at 120 Hz) — and the browser needs part of that for its own work, so your code gets roughly 10 ms. Scrolling and animations feel smooth only if each frame finishes in time. Compositor-only animations (transform/opacity) and scrolling can run on the **compositor thread**, staying smooth even when the main thread is busy.

## Device reality

Developers test on fast laptops. Real users often have:

- Mid-range or low-end Android phones whose CPUs are **4–10× slower** than a MacBook for JavaScript.
- Mobile networks with high latency (50–300 ms RTT) and variable bandwidth.
- Limited memory (the OS kills background tabs).

JavaScript is the most expensive resource byte-for-byte: 100 KB of JS costs far more than 100 KB of images, because it must be downloaded, **parsed, compiled and executed** on the main thread. Always test with **CPU throttling (4×–6×)** and **network throttling** in DevTools, and on a real mid-range phone.

## What comes next

You now know what the browser does to draw a page. To improve it you must measure it in a way that reflects what users actually experience, on their devices and networks. Chapter 2 covers Core Web Vitals, lab versus field data and performance budgets.

!!! summary "Chapter summary"
    - Network (DNS, TCP, TLS, TTFB) → HTML parse (DOM) → CSS (CSSOM) → style → layout → paint → composite.
    - CSS blocks rendering; classic scripts block parsing; use `defer`, critical CSS and preloading.
    - Layout is expensive; composite-only changes (transform, opacity) are cheap.
    - The main thread runs JS, rendering and input; long tasks (>50 ms) hurt everything.
    - Frame budget ≈ 16.7 ms at 60 Hz. Test on slow CPUs and networks.

!!! exercise "Exercises"
    1. Record a page load in DevTools Performance with 4× CPU throttling. Identify the longest task and what it was doing.
    2. Change an animation from `left` to `transform` and compare the Performance recordings (look for "Layout" events).
    3. In the Network panel, find a resource discovered late (started after JS ran). How could it be discovered earlier?

!!! quiz "Quiz"
    1. A page has 3 render-blocking CSS files loaded one after another because each `@import`s the next, each 1 round trip away at 150 ms RTT. How much does this delay first paint at minimum, and how do you fix it?
    2. Which properties can be animated without causing layout or paint, and why?
    3. A frame budget is 16.7 ms at 60 Hz. What is it at 120 Hz, and what does that mean for JavaScript work during scrolling?
    4. Why does a 1 MB JavaScript bundle hurt a mid-range Android phone much more than a laptop, even on the same network?
    5. Why does placing a `<script>` without `defer` at the top of `<body>` delay the rendering of everything below it?
