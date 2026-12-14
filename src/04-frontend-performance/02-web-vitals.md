# Core Web Vitals and Measuring Performance

## Where we are

Chapter 1 explained the rendering pipeline. This chapter decides what to measure: three Core Web Vitals that capture loading (LCP), responsiveness (INP) and visual stability (CLS) as users experience them, measured at the 75th percentile of real visits. It also explains the difference between lab tests and field data, and how to set budgets.

Ideas this chapter uses:

- **Percentile**: p75 is the value that 75% of measurements are at or below; it shows typical worse-than-median experiences without being dominated by extreme outliers.
- **Main thread**: the single thread that runs JavaScript, style, layout and paint (Chapter 1).
- **Layout shift**: visible content moving after it was drawn (Book 01, Chapter 1 showed images without dimensions as one cause).

## The problem

"Fast" is vague. To improve performance, compare options and keep it from regressing, you need **numbers that reflect user experience**, measured on **real users**. Google's **Core Web Vitals** are the industry standard (and affect search ranking).

## First principle: measure user-centric outcomes at the 75th percentile

- **User-centric**: measure what users perceive (when content appears, when the page responds), not internal events like "DOMContentLoaded".
- **Percentiles, not averages**: averages hide the slow experiences. Use the **75th percentile (p75)** — 75% of visits are at least this good — and look at p95 for the tail.
- **Field over lab**: real user data shows real devices and networks; lab tests are for debugging.

## The three Core Web Vitals

| Metric | Measures | Good | Needs improvement | Poor |
|---|---|---|---|---|
| **LCP** — Largest Contentful Paint | Loading: when the largest visible content element (hero image, headline block) is rendered | ≤ 2.5 s | ≤ 4.0 s | > 4.0 s |
| **INP** — Interaction to Next Paint | Responsiveness: delay from a user interaction (tap, click, key) until the next frame is painted; the worst (roughly) interaction during the visit | ≤ 200 ms | ≤ 500 ms | > 500 ms |
| **CLS** — Cumulative Layout Shift | Visual stability: how much visible content unexpectedly moves | ≤ 0.1 | ≤ 0.25 | > 0.25 |

(INP replaced First Input Delay, FID, in March 2024.)

### Supporting metrics

| Metric | Meaning | Use |
|---|---|---|
| **TTFB** — Time to First Byte | Time until the first byte of the HTML response arrives | Diagnoses server, CDN, redirects, network |
| **FCP** — First Contentful Paint | First text/image painted | "Is it happening?" |
| **TBT** — Total Blocking Time (lab only) | Sum of the parts of long tasks beyond 50 ms, between FCP and interactive | Lab proxy for INP |
| **Speed Index** (lab) | How quickly the visible area fills in | Visual progress |

## Understanding LCP

LCP breaks down into four parts — optimize the largest one:

```text
|── TTFB ──|── resource load delay ──|── resource load time ──|── element render delay ──|
 server &      time until the LCP       downloading the          time from downloaded
 network       image request starts     image itself             to painted (blocked by
                                                                  CSS/JS/hydration)
```

Common LCP problems:

- Slow TTFB (no CDN, slow server rendering, redirects).
- LCP image discovered late (set by JS, CSS background, or lazy-loaded by mistake).
- Huge, unoptimized images.
- Render-blocking CSS/JS, or client-side rendering that waits for JS before showing content.

## Understanding INP

An interaction's latency has three parts:

```text
 user taps ─► |── input delay ──|── processing time ──|── presentation delay ──| ─► next frame painted
               main thread busy    your event handlers    style/layout/paint of
               with other work      run                   the update
```

- **Input delay**: something else (a long task, hydration, third-party script) was running when the user tapped.
- **Processing time**: your handlers do too much synchronously.
- **Presentation delay**: the update causes a huge re-render or layout.

## Understanding CLS

Layout shifts happen when visible elements move without user action. Common causes:

- Images/videos/iframes/ads without reserved dimensions.
- Content injected above existing content (banners, cookie notices, "new posts").
- Web fonts swapping with different metrics (text reflows).
- Animations of layout properties (`top`, `height`) instead of `transform`.

Shifts within 500 ms after a user interaction (e.g., expanding an accordion on click) do not count.

!!! challenge "Checkpoint: read real-user data"
    Run PageSpeed Insights on two sites you use. For each, compare the field data (CrUX) with the lab score. You are ready to continue if you can explain any disagreement between them (for example, lab LCP good but field LCP poor) with a concrete reason.

## Lab vs field data

| | Lab (synthetic) | Field (RUM — real user monitoring) |
|---|---|---|
| Tools | Lighthouse, WebPageTest, DevTools Performance panel | `web-vitals` library, CrUX (Chrome UX Report), PageSpeed Insights field section, Search Console, commercial RUM (Sentry, Datadog, SpeedCurve, Vercel Analytics) |
| Conditions | Fixed device and network | Real devices, networks, locations, behaviors |
| Good for | Debugging, CI regression checks, before release | Truth about users; prioritization; Google ranking |
| Limits | Not your real users; no real interactions (INP) | Harder to debug; needs traffic |

### Collect field data yourself

```javascript
import { onLCP, onINP, onCLS, onTTFB } from "web-vitals/attribution";

function send(metric) {
  const body = JSON.stringify({
    name: metric.name, value: metric.value, rating: metric.rating,
    id: metric.id, page: location.pathname,
    attribution: metric.attribution,          // e.g., which element was LCP, which interaction was slow
    release: window.__RELEASE__,
    connection: navigator.connection?.effectiveType,
  });
  navigator.sendBeacon("/rum", body);
}

onLCP(send); onINP(send); onCLS(send); onTTFB(send);
```

The **attribution** build tells you *why*: the LCP element and its sub-parts, the slow interaction's target and phases, the elements that shifted. Segment results by page type, device class, country and release.

## Lab tools you must know

- **Lighthouse** (DevTools → Lighthouse, or CLI / CI): scores and specific recommendations. Run in incognito, mobile preset. Treat the score as a guide, not the goal.
- **WebPageTest**: real devices and locations, filmstrips, waterfall charts, connection views, comparison videos.
- **DevTools Performance panel**: the flame chart of what the main thread is doing; live Core Web Vitals; "Insights" sidebar explaining LCP phases, INP and layout shifts.
- **DevTools Network panel**: waterfall, priorities, initiator chains, cache status, throttling.
- **Coverage panel**: how much loaded JS/CSS was actually used.

### Reading a waterfall

Look for: long TTFB; resources that start late (long gaps before them); long **chains** (A must finish before B starts); many small requests to different origins (connection setup each time); large files; low priority on critical resources.

## Performance budgets

A **budget** is a limit the team agrees not to exceed. Examples:

- LCP p75 ≤ 2.5 s, INP p75 ≤ 200 ms, CLS p75 ≤ 0.1 (field).
- Initial JS ≤ 170 KB (compressed) per route; CSS ≤ 50 KB; LCP image ≤ 150 KB.
- No more than N third-party scripts.

Enforce in CI: Lighthouse CI with assertions, bundle size checks (`size-limit`, bundlewatch), and fail the build on regressions. Review field dashboards after every release.

## What comes next

You can now measure loading, responsiveness and stability. The largest single lever for LCP is loading: getting the right bytes, in the right order, with as few round trips as possible. Chapter 3 covers network, resource hints, images and fonts.

!!! summary "Chapter summary"
    - Core Web Vitals: LCP (loading ≤ 2.5 s), INP (responsiveness ≤ 200 ms), CLS (stability ≤ 0.1), at p75.
    - LCP = TTFB + load delay + load time + render delay. INP = input delay + processing + presentation.
    - CLS comes from unreserved space, injected content, font swaps, layout animations.
    - Field data (RUM) is the truth; lab tools debug. Use the web-vitals attribution build.
    - Set budgets and enforce them in CI.

!!! exercise "Exercises"
    1. Run PageSpeed Insights on three websites you use. Compare field vs lab data and explain differences.
    2. Add `web-vitals` to a project and log metrics with attribution to the console. Find your LCP element.
    3. Use WebPageTest on a slow mobile profile and explain the waterfall's three longest gaps.

!!! quiz "Quiz"
    1. A page's LCP values for 8 visits (seconds): 1.2, 1.4, 1.5, 1.8, 2.1, 2.6, 3.9, 6.0. What is the p75 (use the nearest-rank method), and does it pass the 2.5 s threshold?
    2. Why does Google use INP instead of First Input Delay, and what does INP include that FID did not?
    3. A banner that pushes content down 300 ms after the user clicks "Show more" — does it count towards CLS? Why?
    4. Lighthouse shows a score of 98 but real users report a slow site. Give three reasons the lab could disagree with the field.
    5. Write two performance budgets for a product page that could be enforced automatically in CI.
