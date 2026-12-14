# CSS Fundamentals: How Styling Really Works

## Where we are

Chapter 1 gave the page a meaningful structure, which the browser turns into a DOM tree. CSS decides how each element in that tree looks. The core skill is predicting which rule wins when several rules target the same element, and how big each box really is. Most "CSS is broken" moments come from not knowing these two things.

Ideas this chapter uses:

- **Element and attribute**: the building blocks of HTML, such as `<p class="note">` (Chapter 1).
- **DOM tree**: elements nested inside elements; CSS rules match elements by their position and attributes in this tree.
- **Pixel (px)**: a CSS unit of length; on high-density screens one CSS pixel is drawn with several physical pixels.

## The problem

You write `color: red` and the text is blue. You set `width: 300px` and the box is 340px wide. You add `z-index: 9999` and it is still behind. CSS feels random until you know the few rules the browser actually follows. Then it becomes predictable.

## First principle: rules, matching and conflict resolution

CSS is a list of **rules**. Each rule has a **selector** (which elements) and **declarations** (property: value).

```css
selector {
  property: value;
}

.button.primary {
  background: #2f5bea;
  color: white;
}
```

For every element and every property, the browser must decide **one final value**. When several rules match the same element and set the same property, the browser resolves the conflict using **the cascade**. Understanding the cascade = understanding CSS.

## Three ways to add CSS

```html
<link rel="stylesheet" href="styles.css">            <!-- external file: best -->
<style> p { color: #333; } </style>                  <!-- in the page -->
<p style="color: red">Inline style</p>              <!-- inline: avoid -->
```

## Selectors

```css
p { }                     /* type selector: all <p> */
.card { }                 /* class selector */
#signup { }               /* id selector (avoid for styling; too strong) */
* { }                     /* everything */

.card p { }               /* descendant: p anywhere inside .card */
.card > p { }             /* direct child only */
h2 + p { }                /* p immediately after h2 */
h2 ~ p { }                /* all p siblings after h2 */

a[href^="https"] { }      /* attribute starts with */
input[type="email"] { }

a:hover { }               /* pseudo-classes: state */
button:focus-visible { }
li:first-child { }
li:nth-child(odd) { }
input:invalid { }
.card:has(img) { }        /* parent selector: a card that contains an img */
:is(h1, h2, h3) { }       /* matches any in the list */
:where(.btn) { }          /* like :is but with zero specificity */

p::first-line { }         /* pseudo-elements: parts of elements */
.required::after { content: " *"; }
```

## The cascade: who wins?

When rules conflict, the browser decides in this order (first difference wins):

1. **Origin and importance.** User-agent (browser default) < author (your CSS). `!important` reverses priority. Avoid `!important` except for utilities you really mean.
2. **Cascade layers** (`@layer`): later-declared layers win over earlier ones. Unlayered styles beat layered ones.
3. **Specificity**: more specific selectors win.
4. **Order of appearance**: if all else is equal, the rule that comes **last** wins.

### Specificity

Specificity is a score with three columns: **(IDs, classes/attributes/pseudo-classes, elements/pseudo-elements)**. Compare left to right.

| Selector | Specificity |
|---|---|
| `p` | (0, 0, 1) |
| `.card` | (0, 1, 0) |
| `.card p` | (0, 1, 1) |
| `.card .title:hover` | (0, 3, 0) |
| `#main .card` | (1, 1, 0) |
| `style="..."` (inline) | beats all selectors |
| `:where(...)` | adds (0, 0, 0) |

(1, 0, 0) beats (0, 50, 0). One ID beats any number of classes.

!!! tip "Keep specificity low and flat"
    Style mostly with single classes (`.card-title`). Avoid IDs and deep nesting (`.page .sidebar .card ul li a`). Low specificity makes styles easy to override later. This is the idea behind methodologies like BEM and utility-first CSS (Tailwind).

### Inheritance

Some properties are **inherited** from parent to children: mostly text properties (`color`, `font-family`, `font-size`, `line-height`). Others are not (`margin`, `border`, `background`, `width`). That is why you set `font-family` once on `body`.

```css
body { font-family: system-ui, sans-serif; color: #1d1d1f; line-height: 1.5; }
```

### Cascade layers (modern way to organize)

```css
@layer reset, base, components, utilities;

@layer reset { * { margin: 0; box-sizing: border-box; } }
@layer base { a { color: var(--brand); } }
@layer components { .btn { padding: 8px 16px; } }
@layer utilities { .mt-0 { margin-top: 0; } }
```

Utilities always beat components, no matter the specificity. This solves "specificity wars" in big codebases.

!!! challenge "Checkpoint: predict the winner"
    Create an element `<a id="buy" class="btn primary">Buy</a>` and three rules setting its colour: `a { }`, `.btn.primary { }`, `#buy { }`, in that order. Predict the final colour, then check in DevTools (Styles panel). Then add `!important` to the first rule and predict again. You are ready to continue if both predictions were right and you can explain them with specificity and importance.

## The box model

**Every element is a rectangular box.** From inside to outside:

```text
+-------------------------------------------+
|                 margin                    |   space outside, transparent
|   +-----------------------------------+   |
|   |             border                |   |
|   |   +---------------------------+   |   |
|   |   |         padding           |   |   |   space inside, has background
|   |   |   +-------------------+   |   |   |
|   |   |   |      content      |   |   |   |   width × height
|   |   |   +-------------------+   |   |   |
|   |   +---------------------------+   |   |
|   +-----------------------------------+   |
+-------------------------------------------+
```

By default (`box-sizing: content-box`), `width` sets only the **content**. So `width: 300px; padding: 20px; border: 0` gives a 340px box. That surprises everyone. Fix it once, globally:

```css
*, *::before, *::after { box-sizing: border-box; }
```

Now `width` includes padding and border. Every modern project does this.

### Margin collapse

Vertical margins of block elements sometimes **combine** into one. Two paragraphs with `margin: 20px 0` have 20px between them, not 40px — the larger of the two wins. This only happens vertically, in normal block flow (not in Flexbox or Grid). Knowing this saves hours of confusion.

## Display: how a box behaves

| `display` | Behavior |
|---|---|
| `block` | Takes the full width, starts on a new line (`div`, `p`, `h1`, `section`) |
| `inline` | Flows within text; width/height ignored (`span`, `a`, `strong`) |
| `inline-block` | Flows in text but respects width/height |
| `flex` | Lays out children in a row or column (next chapter) |
| `grid` | Lays out children in rows and columns (next chapter) |
| `none` | Removed completely (not rendered, not read by screen readers) |
| `contents` | The box disappears; its children act as children of the parent |

To hide something visually but keep it for screen readers, use a "visually hidden" class:

```css
.visually-hidden {
  position: absolute; width: 1px; height: 1px; overflow: hidden;
  clip-path: inset(50%); white-space: nowrap;
}
```

## Units

| Unit | Meaning | Use for |
|---|---|---|
| `px` | CSS pixel (not always a physical pixel) | borders, small fixed things |
| `rem` | Relative to the **root** font size (usually 16px) | font sizes, spacing — respects user settings |
| `em` | Relative to the **current element's** font size | padding that scales with text |
| `%` | Relative to the parent (for width) | fluid layouts |
| `vw` / `vh` | 1% of viewport width / height | full-screen sections |
| `dvh` / `svh` / `lvh` | Dynamic/small/large viewport height (handles mobile browser bars) | full-height mobile layouts |
| `ch` | Width of the "0" character | readable line lengths (`max-width: 65ch`) |
| `fr` | Fraction of free space in Grid | grid columns |

!!! tip "Use rem for font sizes"
    If a user sets their browser font size larger (for low vision), `rem` sizes grow with it; `px` sizes do not. Accessibility for free.

### Fluid sizes with clamp()

```css
h1 { font-size: clamp(1.75rem, 1rem + 3vw, 3rem); }
```

"Grow with the screen width, but never smaller than 1.75rem or larger than 3rem." No media queries needed.

## Colors

```css
color: #2f5bea;                 /* hex */
color: rgb(47 91 234);          /* rgb */
color: rgb(47 91 234 / 0.5);    /* with transparency */
color: hsl(226 81% 55%);        /* hue, saturation, lightness: easy to adjust */
color: oklch(0.55 0.2 264);     /* modern, perceptually uniform: best for design systems */
color: color-mix(in oklch, var(--brand) 80%, white);   /* mix colors */
```

## Custom properties (CSS variables)

```css
:root {
  --brand: #2f5bea;
  --space-2: 0.5rem;
  --space-4: 1rem;
  --radius: 8px;
}

.button {
  background: var(--brand);
  padding: var(--space-2) var(--space-4);
  border-radius: var(--radius);
}

/* Dark mode by just changing variables */
@media (prefers-color-scheme: dark) {
  :root { --brand: #7c9bff; }
}
```

Custom properties inherit, can be changed at runtime by JavaScript, and are the foundation of **design tokens** and theming (Book 02/03).

## Positioning

| `position` | Behavior |
|---|---|
| `static` | Default: normal flow |
| `relative` | Normal flow, but can be nudged with `top/left`; becomes the reference for absolute children |
| `absolute` | Removed from flow; placed relative to the nearest **positioned** ancestor |
| `fixed` | Placed relative to the viewport; stays when scrolling |
| `sticky` | Normal until you scroll past a threshold, then sticks (`top: 0`) |

```css
.card { position: relative; }
.card .badge { position: absolute; top: 8px; right: 8px; }   /* corner badge */

.site-header { position: sticky; top: 0; z-index: 10; }
```

### z-index and stacking contexts

`z-index` controls which positioned element is on top. But it only competes **within the same stacking context**. A new stacking context is created by things like `position` + `z-index`, `opacity < 1`, `transform`, `filter`, `isolation: isolate`. A child with `z-index: 9999` cannot escape its parent's stacking context. That is why "z-index 9999 is not working". Fix: find the ancestor that creates the context, or render modals at the end of `<body>` (React portals, or the native `<dialog>` and **popover** API which use the browser's **top layer**).

## Typography basics

```css
body {
  font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  font-size: 1rem;
  line-height: 1.5;          /* unitless: scales with font size */
}
p { max-width: 65ch; }       /* 50–75 characters per line is most readable */
```

Custom web fonts:

```css
@font-face {
  font-family: "Inter";
  src: url("/fonts/inter-var.woff2") format("woff2");
  font-weight: 100 900;      /* variable font: one file, all weights */
  font-display: swap;        /* show fallback text immediately, swap when loaded */
}
```

## Transitions and animations

```css
.button { transition: background-color 150ms ease, transform 150ms ease; }
.button:hover { background-color: #1f46c8; transform: translateY(-1px); }

@keyframes fade-in { from { opacity: 0; } to { opacity: 1; } }
.toast { animation: fade-in 200ms ease-out; }

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation-duration: 0.01ms !important; transition-duration: 0.01ms !important; }
}
```

!!! tip "Animate only transform and opacity"
    Changing `width`, `height`, `top`, `left` forces **layout** on every frame (slow). Changing `transform` and `opacity` can be done by the GPU compositor alone (fast, smooth 60fps). Book 04 explains why.

## A modern CSS reset

```css
*, *::before, *::after { box-sizing: border-box; }
* { margin: 0; }
html { -webkit-text-size-adjust: none; text-size-adjust: none; }
body { min-height: 100dvh; line-height: 1.5; -webkit-font-smoothing: antialiased; }
img, picture, video, canvas, svg { display: block; max-width: 100%; }
input, button, textarea, select { font: inherit; }
p, h1, h2, h3, h4, h5, h6 { overflow-wrap: break-word; }
:focus-visible { outline: 3px solid var(--brand, #2f5bea); outline-offset: 2px; }
```

## What comes next

Each element is now a box with a size, colour and font. The remaining question is where the boxes go: side by side, in columns, or rearranged on a phone screen. Chapter 3 covers layout with Flexbox and Grid, and responsive design.

!!! summary "Chapter summary"
    - CSS = rules; the cascade picks one value per property: importance → layers → specificity → order.
    - Specificity is (IDs, classes, elements). Keep it low; prefer single classes.
    - Use `box-sizing: border-box` everywhere. Remember vertical margin collapse.
    - Display types: block, inline, inline-block, flex, grid, none.
    - Use rem for text, clamp() for fluid sizes, custom properties for tokens and themes.
    - Positioning: relative/absolute/fixed/sticky; z-index works within stacking contexts.
    - Animate transform and opacity; respect reduced motion.

!!! exercise "Exercises"
    1. Write three conflicting rules for one element and predict the winner before checking in DevTools (Elements → Styles shows crossed-out losing rules).
    2. Make a card component with a badge in the top-right corner using relative/absolute positioning.
    3. Build a light/dark theme using only custom properties and `prefers-color-scheme`.
    4. Find a "z-index not working" case: create a parent with `transform` and a child with high z-index, and explain the result.

!!! quiz "Quiz"
    1. Which rule wins for a link inside the menu: `#nav .item a { color: red }` or `.menu .item a:hover { color: blue }` while hovered? Give both specificities.
    2. A box has `width: 200px; padding: 20px; border: 2px solid`. What is its total rendered width with `box-sizing: content-box`, and with `border-box`?
    3. Two stacked paragraphs have `margin-bottom: 20px` and `margin-top: 30px`. What is the vertical gap between them, and why?
    4. The root font size is 16px. A heading has `font-size: 1.5rem` and its child has `font-size: 2em`. What are both sizes in pixels?
    5. An element with `z-index: 9999` still appears behind another with `z-index: 1`. Give a reason using stacking contexts.
