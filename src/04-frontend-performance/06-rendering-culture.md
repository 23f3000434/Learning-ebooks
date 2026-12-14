# Rendering Performance, Layout Stability and a Performance Culture

## Where we are

Chapters 1–5 covered how pages load and how to make loading, JavaScript and caching efficient. This chapter covers what happens after loading: smooth scrolling and animation, layout stability (CLS), server-side rendering performance, and the team practices (budgets, CI checks, ownership) that stop performance from regressing. It ends with an audit playbook and a case study.

Ideas this chapter uses:

- **Compositor**: the part of the browser that combines layers into the final image, able to animate `transform` and `opacity` without the main thread (Chapter 1).
- **CLS**: the sum of unexpected layout shifts in the worst burst of shifts (Chapter 2).
- **Performance budget**: an agreed limit (for example on JavaScript size or LCP) enforced automatically (Chapter 2).

## Part 1: Smooth rendering

### Avoid layout thrashing

Reading layout (`offsetWidth`, `getBoundingClientRect`) after writing styles forces a synchronous layout. Batch reads, then writes (Book 01). Libraries like `fastdom` enforce this; in React, measure in `useLayoutEffect` once, not in loops.

### Reduce style and layout cost

- **Smaller DOM**: Lighthouse warns above ~1,400 nodes. Large DOMs make every style recalculation and layout slower. Virtualize long lists; remove hidden-but-rendered content.
- **Simpler selectors** in very large DOMs (deep descendant and `:has()` selectors over huge trees can cost).
- **CSS containment**: `contain: layout paint` (or `content`) tells the browser changes inside an element do not affect outside layout — limits the work.
- **`content-visibility: auto`** skips rendering of off-screen sections until they approach the viewport; pair with `contain-intrinsic-size` to reserve space:

```css
.comment-section, .long-article-section {
  content-visibility: auto;
  contain-intrinsic-size: auto 800px;
}
```

### Animations

- Animate **transform** and **opacity** only; they can run on the compositor.
- `will-change: transform` promotes an element to its own layer **before** animation starts — use sparingly (each layer costs GPU memory).
- Prefer CSS transitions/animations or the Web Animations API over JS-driven per-frame style changes. If you must, use `requestAnimationFrame`.
- **View Transitions API** for smooth page/state transitions with browser-optimized snapshots.
- Respect `prefers-reduced-motion`.

### Scrolling

- Use `passive: true` for touch/wheel listeners.
- Avoid scroll handlers that do layout work; use IntersectionObserver and **scroll-driven animations** in CSS.
- Sticky elements and large fixed backgrounds can cause repaints; check with DevTools Rendering → "Paint flashing" and "Layer borders".

## Part 2: Preventing layout shift (CLS)

| Cause | Fix |
|---|---|
| Images/video without dimensions | `width`/`height` attributes or `aspect-ratio` |
| Ads, embeds, iframes | Reserve a fixed-size slot; never collapse it when empty without care |
| Dynamically injected banners (cookie consent, promos) | Overlay them (fixed position) instead of pushing content, or reserve space in server HTML |
| Content inserted above current reading position | Insert below, or on user action ("Show 5 new posts") |
| Web font swap | Metric-matched fallback fonts, `size-adjust`, preload key fonts |
| Skeleton sizes differ from final content | Match skeleton dimensions to real content |
| Animations of `height`/`top` | Use `transform` |
| Late-loading CSS for above-the-fold content | Inline critical CSS |

Debug with DevTools Performance → "Layout shifts" track, which highlights the shifted elements, and with web-vitals attribution in the field.

!!! challenge "Checkpoint: remove a layout shift"
    Find a page with a CLS above 0.1 (use the Layout Shift regions in DevTools Rendering). Identify the elements that moved and fix the cause (reserved space, font metrics, or overlay instead of insertion). You are ready to continue if CLS drops below 0.1 in a throttled test.

## Part 3: Performance on the server side of the frontend

For server-rendered apps, the frontend team also owns server render time:

- Fetch data **in parallel**, never sequentially unless dependent.
- Cache expensive data with appropriate freshness.
- Stream: send the shell first, Suspense for slow parts.
- Watch for **N+1 requests** from server components each fetching data separately; batch with DataLoader-style batching or shape queries.
- Keep the render server close to the data (same region as the database/APIs).

## Part 4: A performance culture

Performance degrades naturally as teams add features. Keeping a site fast is a **process**, not a one-time project.

### 1. Make it visible

- A dashboard of field Core Web Vitals per key page type, device class and country, updated daily.
- Annotate deployments on the graphs.
- Share wins and regressions in team channels.

### 2. Tie it to business outcomes

Connect performance to conversion, bounce, engagement and revenue. Many public case studies (retail, travel, media) show measurable conversion gains from faster LCP and better INP. Run your own A/B test (e.g., artificially delay a small % of traffic — ethically and briefly — or compare before/after) to know your numbers. Business impact gets performance work prioritized.

### 3. Prevent regressions automatically

```yaml
# Example: Lighthouse CI assertions in CI
assert:
  assertions:
    largest-contentful-paint: ["error", { maxNumericValue: 2500 }]
    total-blocking-time: ["error", { maxNumericValue: 200 }]
    cumulative-layout-shift: ["error", { maxNumericValue: 0.1 }]
    resource-summary:script:size: ["error", { maxNumericValue: 170000 }]
```

- Bundle size checks on every pull request (comment showing size diff).
- Third-party script additions require review.
- Synthetic monitoring (scheduled Lighthouse/WebPageTest runs) on key pages.

### 4. Ownership

Each page/feature has an owner responsible for its budget. A performance champion or platform team builds tooling and helps diagnose.

## Part 5: A step-by-step audit playbook

When asked "make this site faster", work in this order:

1. **Get field data** (CrUX/PageSpeed Insights, your RUM). Which metric is failing, on which pages, which devices?
2. **Reproduce in the lab** with matching conditions (mobile, throttled).
3. **If LCP is bad**: check TTFB (server/CDN/redirects) → LCP resource discovery and priority → image size/format → render-blocking CSS/JS → client-side rendering/hydration delays.
4. **If INP is bad**: find slow interactions (RUM attribution) → long tasks before input (third parties, hydration) → heavy handlers → large re-renders/layout. Yield, defer, split, reduce JS.
5. **If CLS is bad**: identify shifting elements → reserve space, fix fonts, stop injecting above content.
6. **Fix the biggest item**, deploy, **verify in field data** (CrUX updates over 28 days; your RUM sooner).
7. **Add a guardrail** (budget/CI check) so it does not regress.

## Case study: a slow product page

**Symptoms:** field LCP p75 = 4.8 s on mobile, INP 380 ms, CLS 0.22.

**Findings and fixes:**

| Finding | Fix | Effect |
|---|---|---|
| TTFB 1.4 s: page rendered per request with sequential API calls | ISR with tag revalidation; parallel fetches for dynamic parts | TTFB 0.2 s from CDN |
| Hero image 1.1 MB JPEG, lazy-loaded, set via JS carousel | First slide server-rendered as `<img>` with AVIF, `srcset`, `fetchpriority="high"`; no lazy | LCP resource 120 KB, starts immediately |
| 900 KB JS: whole app hydrated; reviews, carousel, chat widget in main bundle | Server Components for static parts; lazy reviews and chat (facade) | JS 210 KB; hydration long task 900 ms → 180 ms |
| Tag manager with 14 tags running on load | Removed 6 unused tags; rest delayed until idle | Input delay drops |
| "Add to cart" handler recomputed the whole cart synchronously and re-rendered page | Optimistic count update first; heavy work in transition | INP 380 → 140 ms |
| Promo banner injected at top after 1 s; font swap | Banner reserved in server HTML; metric-matched fallback font | CLS 0.22 → 0.03 |

**Result after rollout:** LCP p75 2.1 s, INP 140 ms, CLS 0.03 — and the team added budgets to CI.

The next chapter measures the effect of the main techniques used in this case study (yielding, batched layout, DOM size, reserved space and preloading) in a real browser.


## What comes next

You now know the techniques and how to sustain them. Chapter 7 measures the effect of the main techniques (yielding, batched layout, DOM size, reserved space and preloading) in a real browser, so you know how large each effect really is.

!!! quiz "Quiz"
    1. An animation of `left` from 0 to 300px stutters, but `transform: translateX(300px)` is smooth. Explain why using the pipeline steps.
    2. `will-change: transform` on 500 elements made a page slower. Why?
    3. A cookie banner is inserted at the top of the page 1 second after load. How do you avoid CLS while still showing it?
    4. Your team's LCP regressed by 400 ms over three months with no single bad commit. Which process changes prevent this?
    5. In the case study, the hydration long task fell from 900 ms to 180 ms. Which change made the biggest difference, and why?
