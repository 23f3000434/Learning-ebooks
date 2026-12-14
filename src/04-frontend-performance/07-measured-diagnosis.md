# Frontend Performance, Measured: Interactions, Layout, Shifts and Loading

## Where we are

Chapters 1–6 explained why each technique works. This chapter measures how much each one matters, in real Chrome, using the same browser APIs you use for real-user monitoring. Each measurement corresponds to an earlier chapter: interaction latency (Chapter 4), layout thrashing and DOM size (Chapters 1 and 6), layout shift (Chapter 6) and resource discovery for LCP (Chapter 3).

Ideas this chapter uses:

- **Event Timing and long-animation-frame APIs**: browser APIs that report how long interactions took and which scripts blocked frames (Chapter 2).
- **Forced synchronous layout**: reading a layout property after changing styles, which makes the browser compute layout immediately (Book 01, Chapter 7).
- **Low-entropy image**: an image with very little detail (for example a solid colour), which Chrome does not count as an LCP candidate.

## The problem

The earlier chapters of this book explain what to do: yield to the main thread, batch DOM reads and writes, reserve space for images, preload the LCP resource. Advice is easy to agree with and easy to ignore. This chapter **measures** each technique in a real browser, so that you know how large each effect is and how to verify it in your own application.

All measurements were taken in Google Chrome (headless, driven by Playwright) on an Apple-silicon laptop. Pages were served from a local Python server that added fixed delays to simulate a network. A mid-range Android phone runs JavaScript about **3–5 times slower** than this laptop. To get closer to what real users experience, multiply the main-thread numbers below by that factor, or use DevTools CPU throttling (4× or 6×).

The browser APIs used here are the same ones you use for real-user monitoring (Chapter 2):

```javascript
// interactions (INP is computed from these)
new PerformanceObserver(list => { for (const e of list.getEntries()) record(e); })
  .observe({ type: "event", durationThreshold: 16, buffered: true });
// long animation frames, with script attribution
new PerformanceObserver(list => { ... }).observe({ type: "long-animation-frame", buffered: true });
// layout shifts (CLS) and largest contentful paint (LCP)
new PerformanceObserver(list => { ... }).observe({ type: "layout-shift", buffered: true });
new PerformanceObserver(list => { ... }).observe({ type: "largest-contentful-paint", buffered: true });
```

## First principle: every frontend metric is a timeline — find what the main thread or the network was doing between the user's action (or navigation) and the pixels appearing, and remove or reorder that work

## Measurement 1: a blocking click handler versus a yielding one

A button runs 250 ms of JavaScript, such as filtering a large list, in two ways:

```javascript
// version A: all at once
button.addEventListener("click", () => {
  work(250);                                   // 250 ms synchronous
  output.textContent = "done";
});

// version B: same total work, yielding every 25 ms
button.addEventListener("click", async () => {
  output.textContent = "filtering…";           // immediate feedback
  for (let i = 0; i < 10; i++) {
    await scheduler.yield();                   // let the browser paint and handle input
    work(25);
  }
  output.textContent = "done";
});
```

Event Timing entries for one click:

```text
version  entry        duration  input delay  processing  presentation delay
A        pointerdown  264 ms    1 ms         0 ms        263 ms
A        click        264 ms    1 ms         250 ms      13 ms
B        pointerdown  32 ms     0 ms         0 ms        31 ms
B        click        32 ms     1 ms         0 ms        31 ms
```

The long animation frame observer for version A reported one 261 ms frame with **211 ms of blocking time**, attributed to `BUTTON#b.onclick` with a script duration of 250 ms. Version B produced no long animation frames.

What the numbers show:

- **INP is measured to the next paint**, not to the end of your handler. In version A the user sees nothing for 264 ms, which is in the "needs improvement" range (200–500 ms). On a phone, at 4× slower, it would be about 1 s, which is "poor".
- Version B does the **same total work**, but the browser paints the "filtering…" feedback within 32 ms. The interaction counts as fast, and the user sees the application respond.
- The **long-animation-frame API tells you which script** caused the delay (`invoker`, `sourceURL`, `duration`). Send it with your RUM data, so that a high INP in production points to a specific handler.

`scheduler.yield()` is supported in Chromium browsers and Firefox (Chapter 4). Fall back to `await new Promise(r => setTimeout(r, 0))` elsewhere.

## Measurement 2: layout thrashing

A list of 1,000 rows. Each row's width is read and then set to that width plus one pixel, in two ways:

```javascript
// interleaved: read, write, read, write ... (each read after a write forces a synchronous layout)
for (const r of rows) { const w = r.offsetWidth; r.style.width = (w + 1) + "px"; }

// batched: all reads first, then all writes (one layout)
const widths = rows.map(r => r.offsetWidth);
rows.forEach((r, i) => { r.style.width = (widths[i] + 1) + "px"; });
```

```text
interleaved  131.5 ms   (second run; first run 135.2 ms)
batched        1.8 ms   (second run; first run 1.9 ms)
```

The same work is **73× slower** when reads and writes alternate. Each `offsetWidth` read after a style write forces the browser to recalculate style and layout immediately (a **forced synchronous layout**), so 1,000 rows cost 1,000 layouts. Properties that force layout include `offsetWidth`/`offsetHeight`, `getBoundingClientRect()`, `scrollTop`, `getComputedStyle()` and `innerText`.

In DevTools, the Performance panel shows forced layouts as purple "Layout" blocks with a warning triangle and the stack trace of the read that forced them. Fixes:

- batch reads, then writes;
- use `requestAnimationFrame` for writes;
- read layout from a `ResizeObserver` callback instead of polling;
- animate `transform` and `opacity`, which do not need layout, instead of `width`, `height`, `top` or `left` (Chapter 6).

!!! challenge "Checkpoint: reproduce one measurement"
    Reproduce Measurement 1 or 2 on your machine with the code shown, with and without 4× CPU throttling. You are ready to continue if your numbers show the same ratio (blocking vs yielding, or interleaved vs batched) even though the absolute times differ.

## Measurement 3: DOM size

Rendering a table of N rows with 6 cells each, then forcing layout:

```text
rows      time to insert + layout
50        5.5 ms
1,000     19.3 ms
10,000    217.9 ms   (70,006 elements in the document)
restyle after toggling a class on <body> with 10,000 rows: 60 ms
```

Cost grows roughly linearly with the number of elements, and it is paid again whenever a style change forces the browser to recalculate many elements. The 60 ms here came from a "dark mode" class toggle. At 10,000 rows, every theme toggle, resize or font load costs hundreds of milliseconds on a phone.

Fixes:

- **Virtualise** long lists, rendering only the rows in view plus a buffer, about 50 rows. Use TanStack Virtual, react-window or a custom `IntersectionObserver` implementation. The 50-row case cost 5.5 ms.
- Use `content-visibility: auto` with `contain-intrinsic-size` for long, mostly off-screen sections. The browser then skips layout and paint for them until they approach the viewport.
- Paginate or load results incrementally.

Lighthouse warns above about 1,400 elements. Treat that as a signal to check for heavy interactions, not as a hard limit.

## Measurement 4: layout shift from images without dimensions

A news page with a heading, a 1200×400 image that arrives after 600 ms, and a long paragraph:

```text
<img src="/hero.png">                                                      CLS 0.265  (poor: > 0.25)
<img src="/hero.png" width="1200" height="400" style="width:100%;height:auto">   CLS 0     (good)
```

Without dimensions, the browser lays out the text immediately with a zero-height image. When the image arrives, it inserts 400 pixels and pushes the paragraph down. With `width` and `height` attributes, the browser computes the aspect ratio before the image loads (CSS `aspect-ratio` is derived from the attributes) and reserves the exact space, so nothing moves.

The same principle applies to every late-arriving element:

- ads and embeds need reserved containers with `min-height`;
- web fonts need matching fallback metrics (`size-adjust`, `ascent-override`, Chapter 3);
- banners and cookie notices should overlay the content, not push it;
- skeletons should have the final dimensions.

## Measurement 5: preloading the LCP image

A typical client-rendered page:

- the HTML references a stylesheet and a render-blocking script, each taking 400 ms;
- the hero image (400 ms) is inserted by JavaScript, as in many single-page applications.

```html
<head>
  <link rel="stylesheet" href="/app.css">
  <script src="/app.js"></script>
</head>
<body>
  <div id="root"></div>
  <script>root.innerHTML = '<img src="/hero.png" width="1200" height="600">';</script>
</body>
```

```text
without preload:                                   LCP 840, 824, 820 ms
with <link rel=preload as=image href=/hero.png fetchpriority=high>:   LCP 440, 440, 424 ms
```

Without the preload, the browser **cannot discover the image** until the CSS and script have loaded and the inline script has run. The request chain is CSS/JS (400 ms) → image (400 ms), about 820 ms. With the preload in the `<head>`, the image request starts immediately, **in parallel** with the CSS and JS, and LCP falls to about 440 ms, **47% faster**. Over a real mobile network with 100–300 ms round trips, the saving is larger, because each step in the chain costs at least one round trip.

Better still, put the `<img>` in the server-rendered HTML, so the preload scanner finds it without a hint (Chapter 3), and use `fetchpriority="high"` on it.

A measurement pitfall found while preparing this experiment: the first version used a **solid-colour** image and Chrome reported **no LCP at all**. Since Chrome 112, LCP ignores **low-entropy images** (under 0.05 bits per pixel), such as solid colours and simple placeholders, because they are not meaningful content. If your LCP element is unexpectedly a heading instead of your hero image, check whether the image is a low-entropy placeholder.

## A diagnosis workflow for a real page

1. **Start from field data**: CrUX or your RUM, at p75 per page type and device class (Chapter 2). Decide which metric is failing, and for whom.
2. **Reproduce in the lab** with DevTools on a throttled profile: CPU 4–6× and a "Fast 4G" or "Slow 4G" network. Record a Performance trace of the slow navigation or interaction.
3. **For LCP**, use the LCP breakdown in DevTools (Performance insights) to split the time into four parts. Then shorten the dominant part:
   - time to first byte;
   - resource load delay, which is late discovery (Measurement 5);
   - resource load duration, from size and compression;
   - element render delay, from blocking CSS or JS.
4. **For INP**, find the long interaction in the trace. Split it into input delay (other work running), processing (your handlers) and presentation delay (rendering the update). Then:
   - yield (Measurement 1);
   - reduce work;
   - avoid forced layouts (Measurement 2);
   - shrink the DOM (Measurement 3).
5. **For CLS**, use the Layout Shift regions in DevTools and the `sources` of `layout-shift` entries to find the elements that moved, then reserve their space (Measurement 4).
6. **Verify with the same measurement** you started with, then watch the field data over the next 28 days. CrUX is a rolling 28-day window.

## What comes next

Book 04 is complete. You can measure and improve frontend performance with evidence. The library now turns to the other side of the network: servers. Book 05 starts backend development with APIs, databases and authentication.

!!! summary "Chapter summary"
    - A 250 ms synchronous click handler produced a 264 ms interaction (≈1 s on a phone); yielding every 25 ms with immediate feedback produced 32 ms for the same work; long-animation-frame entries identify the responsible script.
    - Interleaving layout reads and writes over 1,000 elements took 131 ms versus 1.8 ms batched (73×): avoid forced synchronous layouts.
    - DOM cost grows with size (10,000 rows: 218 ms to render, 60 ms per restyle); virtualise lists and use `content-visibility`.
    - An image without dimensions caused CLS 0.265; adding width and height made it 0. Reserve space for everything that arrives late.
    - Preloading a late-discovered hero image cut LCP from ~820 ms to ~440 ms; server-render the image where possible; low-entropy images are not LCP candidates.
    - Diagnose from field data, reproduce with throttled lab traces, break each metric into its parts, fix the dominant part, and verify with the same measurement.

!!! summary "Book 04 summary"
    You understand the browser pipeline and the main thread; you can measure Core Web Vitals in the lab and the field; you can optimize loading (network, hints, images, fonts), JavaScript and interactivity (splitting, yielding, workers, third-party control), caching at every layer, rendering and layout stability; you can build a culture with budgets and guardrails that keeps a site fast; and you have measured the effect of each technique — yielding, batched layout, DOM size, reserved space and preloading — in a real browser. Next: **Book 05 — Backend Foundations.**

!!! exercise "Exercises"
    1. Add the event-timing and long-animation-frame observers above to your application, send the worst interaction per page view to your analytics, and find the slowest handler.
    2. Reproduce Measurement 1 with DevTools CPU throttling at 4× and 6×, and record INP for both versions.
    3. Search your codebase for loops that read layout properties after writing styles; measure one before and after batching.
    4. Measure CLS on your three most important pages with images, ads and fonts loading slowly (DevTools network throttling), and fix every shift above 0.05.
    5. Find your LCP element on mobile, record its LCP breakdown, and apply the fix for the largest part; report the before and after p75 from field data a month later.

!!! quiz "Quiz"
    1. In Measurement 1, the total work was the same (250 ms) in both versions, but INP went from 264 ms to 32 ms. Explain exactly what INP measures that makes this possible.
    2. Interleaved reads and writes on 1,000 rows took 131 ms; batched took 1.8 ms. Estimate the cost of one forced layout from these numbers, and say what it depends on.
    3. Rendering 10,000 rows took 218 ms on a laptop. Estimate the time on a phone 4× slower, and name the fix that makes it roughly constant.
    4. Why did the first version of the LCP experiment (with a solid-colour image) report no LCP at all, and how would that mislead a team?
    5. Preloading the hero cut LCP from ~820 to ~440 ms with 400 ms resources. Write the request timelines for both cases and explain the saving.
