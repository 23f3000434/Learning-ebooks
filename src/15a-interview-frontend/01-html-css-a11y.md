# HTML, CSS and Accessibility

## Where we are

Books 00–14 taught the material. Books 15A, 15B and 15C turn it into interview readiness: questions with model answers, tagged by level, each pointing back to the chapter that teaches it. Book 15A covers frontend. Use it to find gaps: if an answer surprises you, reread the source chapter rather than memorising the answer.

How this book is built:

- Chapter 1: HTML, CSS and accessibility (Book 01, Chapters 1–3; Book 02, Chapter 8).
- Chapter 2: JavaScript and TypeScript (Book 01, Chapters 4–9).
- Chapter 3: React and Next.js (Book 02).
- Chapter 4: browsers, performance and frontend security (Books 04 and 09).
- Chapter 5: UI coding exercises and frontend system design (Book 03).

Ideas this chapter uses:

- **Level tags [J], [M], [S]**: junior, mid-level and senior; a senior answer adds trade-offs, failure cases and measurements.
- **Model answer**: a clear, structured answer (definition, how it works, example, trade-off), not a script to memorise.

## How to use these question banks

Each question has a **model answer**: the core points an interviewer hopes to hear, in plain words. Do not memorize answers word for word. For each question:

1. Answer out loud in your own words first, then compare.
2. Add an example from your own projects ("In my events app, I...").
3. Know the **why** and the **trade-offs**; follow-up questions go there.
4. Revisit the matching book chapter when an answer feels shaky.

Tags show typical level: **[J]** junior, **[M]** mid-level, **[S]** senior.

A typical frontend interview loop has: a JavaScript/fundamentals round, a UI coding round (build a component), a frontend system design round (mid/senior), and a behavioral round (Book 15C).

## HTML

### Q1. What is semantic HTML and why does it matter? [J]

Semantic HTML uses elements that describe meaning — `<header>`, `<nav>`, `<main>`, `<article>`, `<button>`, `<label>` — instead of generic `<div>`s. It matters because: assistive technologies (screen readers) use semantics to navigate and announce content; browsers give built-in behavior (a `<button>` is focusable and works with Enter/Space); search engines understand structure better; and code is easier to read. Use the right element first; add ARIA only when no native element fits.

### Q2. What is the difference between `<div>`, `<span>`, `<section>` and `<article>`? [J]

`<div>` is a generic block container and `<span>` a generic inline container, both without meaning. `<section>` groups thematically related content, usually with a heading. `<article>` is self-contained content that makes sense on its own (a blog post, a comment, a product card) and could be syndicated.

### Q3. Explain `async` vs `defer` on script tags. [J]

Both download the script without blocking HTML parsing. `async` executes as soon as it downloads, in any order, possibly before parsing finishes — good for independent scripts like analytics. `defer` executes after the document is parsed, in document order, before `DOMContentLoaded` — good for application scripts that depend on the DOM or each other. Module scripts (`type="module"`) are deferred by default.

### Q4. What happens when a form is submitted, and how do you validate it? [J]

The browser collects named fields and sends them to the `action` URL with the `method` (GET puts them in the query string; POST in the body), then navigates to the response. In JavaScript apps you usually handle the `submit` event, call `preventDefault()`, and send data with `fetch` — or use framework form actions that keep progressive enhancement. Validate in the browser for user experience (HTML attributes like `required`, `type="email"`, `pattern`, plus custom messages) and **always validate again on the server** for security.

### Q5. What are `data-*` attributes used for? [J]

They store custom data on elements, readable via `element.dataset` in JavaScript and selectable in CSS (`[data-state="open"]`). Common uses: IDs for event delegation, state for styling, test selectors.

## CSS

### Q6. Explain the box model and `box-sizing`. [J]

Every element is a box: content, padding, border, margin. With the default `box-sizing: content-box`, `width` sets only the content width, so padding and border add to the rendered size. With `border-box`, `width` includes padding and border, which makes layouts predictable — most projects set `*, *::before, *::after { box-sizing: border-box; }`.

### Q7. How does CSS specificity work? [J]

When rules conflict, the browser picks by: importance (`!important`), then origin and cascade layers, then **specificity**, then source order. Specificity is counted as (IDs, classes/attributes/pseudo-classes, elements/pseudo-elements): `#nav .item a` = (1,1,1). Inline styles beat selectors. `:where()` has zero specificity; `:is()` and `:not()` take their most specific argument. Keep specificity low and flat (single classes) to avoid wars; cascade layers (`@layer`) help organize resets, libraries and components.

### Q8. Flexbox vs Grid — when do you use each? [J]

Flexbox is one-dimensional: it lays out items in a row or a column and is ideal for toolbars, nav bars, centering and distributing space among items. Grid is two-dimensional: rows and columns together, ideal for page layouts, card grids and anything that must align in both directions. They combine well: Grid for the page structure, Flexbox inside components.

### Q9. How do you center an element horizontally and vertically? [J]

Modern answer: on the parent, `display: grid; place-items: center;` or `display: flex; justify-content: center; align-items: center;`. For a single block with known width, `margin-inline: auto` centers horizontally. For absolutely positioned elements: `inset: 0; margin: auto;` with a set size, or `top: 50%; left: 50%; transform: translate(-50%, -50%)`.

### Q10. Explain `position` values. [J]

`static` (default, normal flow); `relative` (normal flow, offset visually, and becomes the containing block for absolute children); `absolute` (removed from flow, positioned relative to the nearest positioned ancestor); `fixed` (relative to the viewport, stays on scroll — unless an ancestor has a transform); `sticky` (acts relative until a scroll threshold, then sticks within its scroll container).

### Q11. What creates a stacking context, and why does my `z-index` not work? [M]

`z-index` only compares elements within the same **stacking context**. New contexts are created by positioned elements with a `z-index`, and by `opacity < 1`, `transform`, `filter`, `isolation: isolate`, `position: fixed/sticky`, and others. A child with `z-index: 9999` cannot escape a parent context that is below another element. Fix by restructuring, raising the parent's context, or rendering overlays in a portal near the root.

### Q12. How do you build responsive layouts today? [J/M]

Mobile-first CSS with `min-width` media queries; fluid units (`%`, `rem`, `vw`, `clamp()` for fluid type and spacing); Flexbox and Grid with intrinsic sizing (`repeat(auto-fill, minmax(16rem, 1fr))`); responsive images (`srcset`, `sizes`, `<picture>`); and **container queries** (`@container`) so components adapt to the space they are given rather than the viewport.

### Q13. `rem` vs `em` vs `px`? [J]

`px` is a fixed CSS pixel. `em` is relative to the element's own font size (compounds when nested). `rem` is relative to the root font size, so it respects the user's browser font setting and does not compound — the usual choice for font sizes and spacing.

### Q14. How do you approach CSS architecture in a large app? [M/S]

Options: utility-first (Tailwind) with design tokens in config; CSS Modules for locally scoped component styles; component libraries built on design tokens (CSS custom properties) for color, spacing and typography; cascade layers to order resets, base, components and utilities. Principles: tokens as the single source of truth, low specificity, co-located component styles, no global leakage, and a documented component library (Storybook). Runtime CSS-in-JS has fallen out of favor for server components and performance; zero-runtime options remain.

### Q15. How do CSS custom properties differ from Sass variables? [M]

Sass variables are compiled away at build time and are static. CSS custom properties live in the browser: they cascade and inherit, can be changed at runtime (themes, dark mode via a class or media query), can be scoped to components, and can be read or set from JavaScript.

!!! challenge "Checkpoint: answer aloud"
    Pick five HTML and CSS questions from this chapter and answer each aloud in under 90 seconds before reading the model answer, recording yourself. You are ready to continue if at least four of your answers covered the main point of the model answer and included a concrete example.

## Accessibility

### Q16. How do you make a web app accessible? [J/M]

Use semantic HTML; ensure everything works with a keyboard and has visible focus; label every form control; provide text alternatives (alt text, captions); meet color contrast (WCAG AA 4.5:1 for normal text) and do not rely on color alone; manage focus for dynamic UI (dialogs, route changes); announce dynamic updates with live regions; respect user preferences (`prefers-reduced-motion`, zoom to 200%). Test with axe, keyboard-only navigation and a screen reader.

### Q17. When should you use ARIA? [M]

"No ARIA is better than bad ARIA." Use native elements first. Use ARIA to add semantics native HTML cannot express: roles for custom widgets (tabs, combobox), states (`aria-expanded`, `aria-selected`), relationships (`aria-controls`, `aria-describedby`), and live regions. If you add a role, you must also implement the expected keyboard behavior — ARIA changes what is announced, not how it behaves.

### Q18. How do you build an accessible modal dialog? [M]

Use the native `<dialog>` element with `showModal()` where possible: it handles the top layer, `Escape` to close, and making background content inert. Otherwise: `role="dialog"`, `aria-modal="true"`, a labelled title (`aria-labelledby`); move focus into the dialog on open; trap focus inside; close on `Escape`; make the background inert; and **return focus** to the element that opened it on close.

### Q19. What is the difference between `display: none`, `visibility: hidden` and a visually-hidden class? [M]

`display: none` removes the element from layout and from the accessibility tree. `visibility: hidden` keeps its layout space but hides it from users and assistive technologies. A "visually hidden" (sr-only) class clips the element to 1 px off-screen so it is invisible but still read by screen readers — used for extra context like "(opens in new tab)" or skip links. `aria-hidden="true"` hides content from assistive technologies only.

### Q20. How do you test accessibility? [M]

Automated tools (axe in browser extensions and CI, Lighthouse) catch around a third of issues. Then manual checks: tab through everything (order, focus visibility, traps), zoom to 200%, check contrast, use a screen reader (VoiceOver, NVDA) on key flows, and review with real users with disabilities when possible.

### Q21. What is WCAG, and what does "WCAG 2.2 AA" require in practice? [M]

The Web Content Accessibility Guidelines, organized under four principles (Perceivable, Operable, Understandable, Robust) with levels A, AA and AAA; AA is the usual legal target. In practice: text contrast 4.5:1 (3:1 for large text and UI components), everything keyboard-operable with a visible focus indicator that is not hidden by sticky elements, content that reflows at 320 px wide, labels and helpful error messages, captions and text alternatives, and status messages exposed to assistive technology. WCAG 2.2 added target size (at least 24 × 24 px), alternatives to dragging, focus not obscured, accessible authentication (no memory tests; allow paste and password managers), consistent help and no redundant entry.

### Q22. How do you handle accessibility in a single-page React app? [M/S]

Route changes: give each page a unique title, and announce navigation (Next.js has a route announcer) or move focus to the new page's `<h1>`. Dynamic updates: one polite live region for messages like "Saved" or "3 results". Focus management: into modals and back to the opener, to a sensible element after deletions, to the first error after a failed submit. Composite widgets use roving tabindex and follow the WAI-ARIA Authoring Practices — in production, build on headless libraries such as Radix or React Aria. Enforce it with `eslint-plugin-jsx-a11y`, role-based Testing Library queries, and axe in component and Playwright tests.


## What comes next

Chapter 2 moves from markup and styling to the language that drives the page: JavaScript and TypeScript questions on the event loop, closures, `this`, promises and types.

!!! quiz "Quiz"
    1. An interviewer asks why `<div onclick>` is worse than `<button>`. Give three specific reasons.
    2. Explain why `z-index: 9999` on a child does not appear above a sibling of its parent.
    3. A modal dialog must be accessible. List five requirements.
    4. What is the difference between `rem`, `em` and `px` in responsive design, and which would you use for font sizes?
    5. When would you choose Grid over Flexbox for a layout? Give an example of each.
