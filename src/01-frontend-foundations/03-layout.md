# Layout: Flexbox, Grid and Responsive Design

## Where we are

Chapter 2 made every element a box with a size and style. This chapter decides where those boxes go. Flexbox arranges items along one direction; Grid arranges them in rows and columns at once; responsive design changes the arrangement with the screen or container size. These are the tools behind every real interface you will build in Books 02 and 13.

Ideas this chapter uses:

- **Box model**: every element is content + padding + border + margin; use `box-sizing: border-box` (Chapter 2).
- **Display type**: `block`, `inline`, `flex` and `grid` decide how a box and its children are laid out (Chapter 2).
- **Viewport**: the visible area of the page in the browser window; its width changes from about 360 CSS pixels on phones to 1,920 or more on desktops.

## The problem

Placing boxes side by side, centering things, making columns, and making it all work on a 360px phone and a 2560px monitor. Before 2017 this needed hacks (floats, tables, clearfix). Today we have two layout systems that solve almost everything: **Flexbox** and **Grid**.

## First principle: one dimension or two?

- **Flexbox** = layout in **one dimension**: a row *or* a column. Items share space along that line. Great for navbars, toolbars, button groups, centering, cards in a row that wrap.
- **Grid** = layout in **two dimensions**: rows *and* columns at the same time. Great for page layouts, galleries, dashboards, forms with aligned labels.

A simple rule: if you are thinking "these things go in a line", use Flexbox. If you are thinking "these things go in a table-like structure", use Grid. You will often nest them.

## Flexbox

```css
.container { display: flex; }
```

The container becomes a **flex container**; its direct children become **flex items**.

### The two axes

```text
flex-direction: row (default)

  main axis  ───────────────────────────►
  ┌──────────────────────────────────────┐   │
  │ [item 1] [item 2] [item 3]           │   │ cross axis
  └──────────────────────────────────────┘   ▼
```

- **Main axis**: the direction items flow (`flex-direction: row` → horizontal; `column` → vertical).
- **Cross axis**: perpendicular to it.

### Container properties

```css
.container {
  display: flex;
  flex-direction: row;           /* row | column | row-reverse | column-reverse */
  justify-content: space-between;/* alignment on MAIN axis:
                                    flex-start | center | flex-end | space-between | space-around | space-evenly */
  align-items: center;           /* alignment on CROSS axis: stretch (default) | flex-start | center | flex-end | baseline */
  flex-wrap: wrap;               /* allow items to go to the next line */
  gap: 1rem;                     /* space between items (much better than margins) */
}
```

### Item properties: flex-grow, flex-shrink, flex-basis

```css
.item { flex: 1 1 200px; }   /* shorthand: grow shrink basis */
```

- **flex-basis**: the starting size before free space is shared (`200px`, or `auto` = use width/content).
- **flex-grow**: how much of the **extra** space this item takes (relative to others). `0` = do not grow.
- **flex-shrink**: how much it gives up when space is too small. `0` = never shrink.

Common values:

| Shorthand | Meaning |
|---|---|
| `flex: 1` | Grow and shrink equally, basis 0 → equal-width columns |
| `flex: auto` | Grow/shrink, but start from content size |
| `flex: none` | Fixed: do not grow or shrink |
| `flex: 0 0 250px` | Exactly 250px (a fixed sidebar) |

### Real patterns

**Perfect centering** (the famous "how do I center a div"):

```css
.center { display: flex; justify-content: center; align-items: center; min-height: 100dvh; }
```

**Navbar with logo left, links right:**

```css
.navbar { display: flex; align-items: center; gap: 1rem; }
.navbar .logo { margin-right: auto; }   /* auto margin eats all free space */
```

**Sidebar + flexible content:**

```css
.layout { display: flex; }
.sidebar { flex: 0 0 260px; }
.content { flex: 1; min-width: 0; }   /* min-width: 0 lets long content shrink instead of overflowing */
```

!!! warning "The min-width: 0 trap"
    Flex items default to `min-width: auto`, meaning they refuse to shrink below their content's width. A long URL or a wide table inside then overflows the page. Add `min-width: 0` (or `overflow: hidden`) to the flexible item.

**Cards that wrap:**

```css
.cards { display: flex; flex-wrap: wrap; gap: 1rem; }
.card { flex: 1 1 280px; }   /* at least ~280px, grow to fill the row */
```

!!! challenge "Checkpoint: build a navbar and a card row"
    Build a navbar with the logo on the left and links on the right using Flexbox, and below it three cards that sit side by side on wide screens and stack on narrow ones, without media queries (use `flex-wrap` or Grid `auto-fill`). You are ready to continue if resizing the window from 1,200px to 360px never causes horizontal scrolling.

## Grid

```css
.grid {
  display: grid;
  grid-template-columns: 200px 1fr 1fr;   /* three columns */
  grid-template-rows: auto 1fr auto;
  gap: 1rem;
}
```

- `fr` = a fraction of the remaining free space. `1fr 2fr` = second column is twice the first.
- `repeat(4, 1fr)` = four equal columns.
- `minmax(200px, 1fr)` = at least 200px, at most one fraction.

### The most useful line of CSS: responsive grid without media queries

```css
.gallery {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 1rem;
}
```

"Fit as many columns of at least 220px as possible; stretch them to fill the row." On a phone: 1 column. Tablet: 3. Desktop: 5. Zero media queries.

(`auto-fit` vs `auto-fill`: with few items, `auto-fit` stretches them to fill the row; `auto-fill` keeps empty column tracks.)

### Placing items

```css
.header  { grid-column: 1 / -1; }      /* from line 1 to the last line: full width */
.feature { grid-column: span 2; grid-row: span 2; }
```

### Named template areas (readable page layouts)

```css
.page {
  display: grid;
  grid-template-columns: 240px 1fr;
  grid-template-rows: auto 1fr auto;
  grid-template-areas:
    "header  header"
    "sidebar main"
    "footer  footer";
  min-height: 100dvh;
}
.page > header { grid-area: header; }
.page > nav    { grid-area: sidebar; }
.page > main   { grid-area: main; }
.page > footer { grid-area: footer; }

@media (max-width: 768px) {
  .page {
    grid-template-columns: 1fr;
    grid-template-areas: "header" "main" "sidebar" "footer";
  }
}
```

### Subgrid

`grid-template-columns: subgrid` lets a nested grid use the parent's column lines — perfect for card lists where titles, images and buttons should align across cards.

```css
.cards { display: grid; grid-template-columns: repeat(3, 1fr); }
.card  { display: grid; grid-row: span 3; grid-template-rows: subgrid; }
```

### Alignment in Grid

```css
.grid { justify-items: center; align-items: start; place-items: center; }  /* items inside cells */
.grid { justify-content: center; align-content: center; }                  /* the whole grid */
```

## Responsive design

**Responsive design** means one website that adapts to any screen size.

### Mobile-first

Write the base CSS for small screens, then add media queries for bigger screens with `min-width`:

```css
.nav-links { display: none; }               /* phones: hidden behind a menu button */

@media (min-width: 768px) {
  .nav-links { display: flex; gap: 1rem; }  /* tablets and up */
}
@media (min-width: 1200px) {
  .container { max-width: 1140px; margin-inline: auto; }
}
```

Why mobile-first? Phones are the majority of web traffic, the base CSS is usually simpler, and phones download less override CSS.

### Choose breakpoints by content, not by devices

Do not chase specific phone models. Resize the browser slowly; where the design breaks, add a breakpoint. Common rough values: 640px, 768px, 1024px, 1280px.

### Container queries: components that adapt to their container

Media queries look at the **viewport**. But a card might be in a wide main area or a narrow sidebar on the same screen. **Container queries** let a component respond to the size of **its container**:

```css
.card-list { container-type: inline-size; }

.card { display: grid; gap: 0.5rem; }
@container (min-width: 500px) {
  .card { grid-template-columns: 160px 1fr; }   /* image left, text right when there is room */
}
```

This makes truly reusable components — very important in design systems.

### Other media features

```css
@media (prefers-color-scheme: dark) { }
@media (prefers-reduced-motion: reduce) { }
@media (hover: hover) and (pointer: fine) { }   /* real mouse: safe to rely on hover */
@media (orientation: landscape) { }
@media print { .no-print { display: none; } }
```

### Touch targets

Buttons and links on touch screens should be at least **44×44 CSS pixels** (WCAG recommends 24px minimum, Apple/Google guidelines say 44–48). Small targets cause mis-taps.

## Modern CSS features worth knowing (2026)

| Feature | What it does |
|---|---|
| **Nesting** | Write `.card { & .title { } &:hover { } }` natively, no preprocessor |
| **`:has()`** | Parent/relational selector: `.field:has(input:invalid) { }` |
| **Container queries** | Responsive components |
| **`@layer`** | Control the cascade order |
| **Logical properties** | `margin-inline`, `padding-block`, `inset-inline-start` — work for right-to-left languages (Arabic, Urdu, Hebrew) |
| **`aspect-ratio`** | `aspect-ratio: 16 / 9` reserves the shape of videos and images |
| **View Transitions** | Animated transitions between page states or pages |
| **Scroll-driven animations** | Animations tied to scroll position, no JS |
| **Popover API + anchor positioning** | Tooltips and menus that position themselves relative to a button, without JS libraries |
| **`@scope`** | Limit styles to a subtree |
| **`text-wrap: balance / pretty`** | Better-looking headline and paragraph wrapping |

!!! note "Check support"
    Before using a new feature in production, check browser support on caniuse.com or MDN's "Baseline" badge. "Baseline Widely available" means safe in all major browsers for 2.5+ years.

## How CSS is organized in real projects

As apps grow, global CSS becomes messy: names collide and nobody dares delete anything. Approaches:

| Approach | Idea | Example |
|---|---|---|
| **BEM naming** | `.block__element--modifier` convention | `.card__title--large` |
| **CSS Modules** | Class names are made unique per file automatically | `import styles from "./Card.module.css"` |
| **Utility-first** | Small single-purpose classes composed in HTML | Tailwind: `class="flex items-center gap-4 p-4"` |
| **CSS-in-JS** | Styles written in JavaScript | styled-components, Emotion (runtime cost); vanilla-extract, Panda (zero-runtime) |
| **Component libraries with tokens** | Shared design system | Book 03 |

In 2026, the most common choices for new React projects are **Tailwind CSS** and **CSS Modules**, often with a design system on top. Runtime CSS-in-JS has fallen out of favor because it costs performance and does not fit well with React Server Components.

## What comes next

You can now structure, style and lay out static pages. To make pages respond to the user (open menus, validate forms, load data), you need a programming language. Chapter 4 starts JavaScript with values, types, functions and the collections you will use constantly.

!!! summary "Chapter summary"
    - Flexbox for one dimension; Grid for two. Nest them freely.
    - Flex: `justify-content` (main axis), `align-items` (cross axis), `gap`, `flex: grow shrink basis`. Remember `min-width: 0`.
    - Grid: `fr`, `repeat`, `minmax`, `auto-fill`, template areas, subgrid.
    - Responsive: mobile-first, content-based breakpoints, container queries for components.
    - Use modern features: nesting, `:has()`, logical properties, `aspect-ratio`, popover.

!!! exercise "Exercises"
    1. Build a navbar: logo left, links center, button right, using Flexbox only.
    2. Build a photo gallery that shows 1–5 columns depending on width, with no media queries.
    3. Build a full page layout (header, sidebar, main, footer) with Grid template areas that stacks on mobile.
    4. Make a card component that is vertical in narrow containers and horizontal in wide ones using container queries.

!!! quiz "Quiz"
    1. A flex container is 600px wide with two items: `flex: 1 1 0` and `flex: 2 1 0`. How wide is each? What if the container also has `gap: 30px`?
    2. A grid container 700px wide uses `grid-template-columns: repeat(auto-fill, minmax(200px, 1fr))` with no gap. How many columns are there and how wide is each?
    3. A flex item containing a long URL overflows its container instead of shrinking. Which single property fixes it, and why is it needed?
    4. When should you use a container query instead of a media query? Give a concrete component example.
    5. You need a dashboard with a header across the top, a sidebar, a main area and a footer. Flexbox or Grid for the page skeleton? Write the `grid-template-areas` value.
