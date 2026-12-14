# Visual Design: Typography, Colour, Spacing, Layout and Hierarchy

## The problem

An engineer builds an admin dashboard, and it works but looks amateurish:

- six font sizes chosen by eye;
- grey text that is hard to read;
- inconsistent padding;
- a dozen colours with no meaning;
- everything equally bold, so nothing stands out.

Users trust it less and make more mistakes in it. Visual design is not decoration. It is how an interface communicates structure, importance and state. Most of it follows systematic rules that engineers can learn and apply consistently.

## First principle: visual design communicates hierarchy and meaning through a small, consistent set of values — a type scale, a spacing scale, a colour palette with semantic roles — applied by rules rather than by eye

## Typography

Most interface content is text, so typography matters more than any other visual choice.

### Typeface choice

For product UI, use a highly legible sans-serif designed for screens:

- system font stacks, which are free, fast and native-looking: `-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, ...`;
- Inter, IBM Plex Sans, Source Sans, Noto Sans.

Noto Sans covers almost every script, including Devanagari, Tamil, Bengali and Arabic, which matters for multilingual Indian products. Use at most two families: one for UI and body text, optionally one for headings or brand. Use a monospace font for code and tabular IDs.

Use **tabular figures** (`font-variant-numeric: tabular-nums`) in tables, prices and timers. Then digits align in columns and numbers do not jitter as they change.

### Size, line length and line height

| Property | Guideline |
|---|---|
| Body text size | 16 px on the web (browser default; smaller hurts readability and triggers zoom on iOS inputs below 16 px) |
| Line length | 45–75 characters for reading text (`max-width: 65ch`) |
| Line height | 1.4–1.6 for body text; tighter (1.1–1.3) for large headings |
| Paragraph spacing | Larger than line spacing, so paragraphs read as units |

### A type scale

Choose sizes from a **modular scale**, where each step is the previous one multiplied by a ratio such as 1.25 (major third):

```css
:root {
  --text-xs: 0.75rem;    /* 12 px — captions, metadata */
  --text-sm: 0.875rem;   /* 14 px — secondary text, dense tables */
  --text-base: 1rem;     /* 16 px — body */
  --text-lg: 1.25rem;    /* 20 px — section headings */
  --text-xl: 1.5625rem;  /* 25 px */
  --text-2xl: 1.953rem;  /* 31 px — page titles */
  --text-3xl: 2.441rem;  /* 39 px — marketing headings */
}
```

Using rem units respects user font-size settings (accessibility, Book 01). Use **fluid type** for large headings (`font-size: clamp(1.75rem, 1.2rem + 2vw, 2.5rem)`).

### Hierarchy with weight and colour, not only size

Each text element has several ways to express importance: size, weight (400 regular / 500–600 medium–semibold / 700 bold) and colour (primary text, secondary text, muted text). Combine them **sparingly**. A common pattern for a list item:

```text
Order #81234                         ₹2,499.00      ← 16 px semibold, primary colour
Asha Rao · 3 items · Paid            Today, 10:42    ← 14 px regular, secondary colour
```

Using bold for everything means nothing stands out. Emphasis works only by contrast with what is not emphasized.

## Colour

### Semantic palette

Define colours by **role**, not by hue, and use them consistently:

| Role | Use |
|---|---|
| Neutral scale (8–10 greys) | Text, backgrounds, borders, dividers |
| Primary / brand | Primary actions, links, selection, focus |
| Success | Completed, positive changes |
| Warning | Needs attention, not failed |
| Danger / error | Errors, destructive actions |
| Info | Neutral information |

Each role needs a **scale of shades** (50–900) for backgrounds, borders, text and hover states. Tailwind's palettes and Radix Colors provide well-designed scales. Radix defines what each step is for: app background, subtle background, component background, borders, solid colour, text.

### Contrast

WCAG 2.2 AA requires:

- **4.5:1** for normal text;
- **3:1** for large text (≥ 24 px regular, or ≥ 18.66 px bold);
- **3:1** for UI component boundaries and meaningful graphics, such as input borders, icons and focus indicators.

Contrast ratios computed with the WCAG relative-luminance formula for this book:

| Foreground on background | Ratio | Passes AA for body text? |
|---|---|---|
| `#777777` on white | 4.48 | **No** (just below 4.5) |
| `#767676` on white | 4.54 | Yes — the lightest grey that passes |
| `#9CA3AF` (Tailwind gray-400) on white | 2.54 | No — common placeholder/secondary colour that fails |
| `#595959` on white | 7.00 | Yes, also AAA |
| `#2563EB` (blue-600) on white | 5.17 | Yes |
| White on `#16A34A` (green-600) | 3.30 | Only for large text |
| White on `#15803D` (green-700) | 5.02 | Yes |

Light grey secondary text and white text on mid-green "success" buttons are the most common contrast failures in real products. Check colours in browser dev tools (the contrast ratio is shown in the colour picker), or with axe and Lighthouse. **APCA**, the perceptual contrast model proposed for WCAG 3, rates contrast differently for light and dark text and is worth knowing, but WCAG 2.x is the legal standard today.

### Do not rely on colour alone

About 8% of men and 0.5% of women of Northern European descent have some form of colour vision deficiency, most commonly red–green. Never convey meaning by colour alone. Add icons, text labels or patterns: an error field gets a red border **and** an error icon **and** a message. In charts, use distinguishable palettes and direct labels (Book 31 and the data-visualization guidance in Chapter 6).

### Dark mode

Dark mode is not inverted colours:

- Use dark grey surfaces (for example `#121212`), not pure black, which causes halation around text. Express elevation with lighter surfaces instead of shadows.
- Desaturate bright colours, because saturated colours vibrate on dark backgrounds.
- Recheck every contrast ratio.
- Implement it with semantic tokens (Chapter 5), so that components reference `--color-surface` and `--color-text`, not `#ffffff`. Respect `prefers-color-scheme` and offer a manual toggle.

## Spacing and layout

### A spacing scale

Use a consistent scale based on 4 px or 8 px:

```css
:root {
  --space-1: 4px;  --space-2: 8px;  --space-3: 12px; --space-4: 16px;
  --space-6: 24px; --space-8: 32px; --space-12: 48px; --space-16: 64px;
}
```

Every margin, padding and gap comes from the scale. Arbitrary values (13 px here, 17 px there) create visual noise that users perceive even when they cannot name it.

### Spacing communicates grouping

Following Gestalt proximity (Chapter 1), **space between groups must be clearly larger than space within groups**:

```text
Label            ← 4–8 px to its own input
[ input       ]
                 ← 20–24 px to the next field group
Label
[ input       ]
                 ← 32–48 px to the next section
Section heading
```

Use **more whitespace** than feels natural at first. Crowded interfaces feel complex. Dense data tables are an exception: there density is a feature, so offer compact and comfortable density options.

### Alignment and grids

- Align elements to a small number of vertical lines. Every unnecessary alignment line adds visual complexity.
- **Left-align** text in left-to-right languages. Centred text is acceptable only for short headings and empty states.
- **Right-align numbers** in tables, so that place values line up, together with tabular figures.
- Use CSS Grid for page layout and Flexbox for components (Book 01). A 12-column grid with consistent gutters is a common responsive foundation. Content-based breakpoints work better than device-based ones.

### Layout patterns

| Pattern | Use |
|---|---|
| Sidebar + content | Admin apps, dashboards, settings |
| Top navigation + content | Marketing sites, simpler apps |
| Master–detail (list + detail pane) | Email, tickets, orders |
| Cards grid | Browsable collections with images |
| Single-column centred | Forms, articles, checkout (reduces distraction) |
| Dashboard grid | KPIs on top, trends below, details last |

## Visual hierarchy in practice: a checklist

For any screen:

1. What is the **one primary action**? It should be the most prominent element: a solid primary-coloured button. There should be at most one per view region.
2. Secondary actions use outline or subtle buttons, and tertiary actions use text links. Destructive actions use danger styling and are separated from the others.
3. Is the **page title** clearly the largest text? Are section headings clearly smaller than the page title and larger than the body?
4. Is **supporting information** (metadata, help text) visually quieter, using secondary colour and smaller size?
5. **Squint test**: blur the screenshot (or squint). Do the important elements still stand out, and do the groups still read as groups?
6. Can anything be **removed**? Borders replaced by spacing, redundant labels, decorative elements, duplicated information.

## Icons, images and depth

- Use one **icon set** with a consistent stroke width and style (Lucide, Heroicons, Material Symbols, Phosphor), at standard sizes (16/20/24 px) aligned with the text. Icons without text labels are often ambiguous: label them, or at least provide tooltips and accessible names.
- **Images**: specify dimensions or aspect ratio to prevent layout shift (Book 04), use modern formats, and write meaningful alt text (Book 01).
- **Depth and elevation**: use shadows sparingly to show layering (menus, dialogs, dragged items). Define a few elevation levels as tokens. Avoid both heavy shadows and completely flat designs where clickable elements become indistinguishable from static ones.

## Data-dense interfaces

Internal tools and B2B products are mostly tables, forms and dashboards:

- **Tables**: right-aligned numbers, sticky headers, column sorting with a visible indicator, adequate row height (40–48 px comfortable, 32 px compact), zebra striping or row dividers (not both), hover highlight, row selection with bulk actions, truncation with full value on hover, and empty and loading states.
- **Dashboards**: lead with the few metrics that drive decisions. Show comparisons (vs last period, vs target) instead of raw numbers alone. Choose chart types by question: trends → line, comparison across categories → bar, part-to-whole of a few categories → stacked bar (pies only for 2–3 parts). Start bar axes at zero.
- **Status**: consistent badges with colour plus text ("Paid", "Failed", "Pending").

!!! summary "Chapter summary"
    - Typography: legible screen fonts (system, Inter, Noto for Indian scripts), 16 px body, 45–75 character lines, 1.4–1.6 line height, a modular type scale in rem, tabular figures for numbers, hierarchy through restrained use of size, weight and colour.
    - Colour: semantic roles with shade scales; WCAG AA contrast of 4.5:1 (text) and 3:1 (large text, UI components) — `#767676` is the lightest passing grey on white, and gray-400 and white-on-green-600 fail; never colour alone; dark mode with dark grey surfaces, desaturated colours and semantic tokens.
    - Spacing: a 4/8 px scale, larger gaps between groups than within; left-aligned text, right-aligned numbers, grids and standard layout patterns.
    - Apply the hierarchy checklist: one primary action, clear heading levels, quiet metadata, squint test, remove what is not needed.
    - Use consistent icon sets with labels, sized images, few elevation levels, and specific conventions for tables and dashboards.

!!! exercise "Exercises"
    1. Audit a screen you built: list every font size, colour and spacing value used, then refactor them onto a type scale, palette and spacing scale.
    2. Check the contrast of all text and UI-component colours in your app with dev tools or axe and fix failures.
    3. Implement dark mode for a component library using semantic CSS custom properties and `prefers-color-scheme`.
    4. Redesign a data table following the table guidelines (alignment, tabular numbers, density options, states).
    5. Apply the squint test to three screens of a product you admire and three of your own; write down what creates the difference.
