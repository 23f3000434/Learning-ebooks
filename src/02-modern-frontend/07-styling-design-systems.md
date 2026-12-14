# Styling React Apps and Building Design Systems

## Where we are

Chapter 6 completed how React apps are rendered. This chapter is about how they look, consistently, across many pages and teams. It builds on CSS fundamentals and custom properties (Book 01, Chapters 2–3) and introduces design tokens, component libraries built on accessible primitives, and Storybook, which together form a design system.

Ideas this chapter uses:

- **CSS custom property**: a variable defined in CSS (`--color-primary`) that can change by theme or context (Book 01, Chapter 2).
- **Headless component**: a component that provides behaviour and accessibility (keyboard handling, ARIA) but no styles.
- **Visual regression test**: comparing screenshots before and after a change to detect unintended visual differences.

## The problem

In a small app, any CSS approach works. In an app with 50 developers and 500 components, styling problems become serious: inconsistent buttons, five shades of "primary blue", class name collisions, dead CSS nobody dares delete, and dark mode bolted on late. A **design system** solves this by making the right choice the easy choice.

## Styling options in React (2026)

| Approach | Example | Strengths | Weaknesses |
|---|---|---|---|
| **Tailwind CSS** | `className="flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2"` | Fast to write, consistent scale, no naming, tiny CSS output, works with Server Components | Long class lists; needs discipline to extract components |
| **CSS Modules** | `import s from "./Button.module.css"; className={s.primary}` | Real CSS, locally scoped names, zero runtime | Separate files; theming needs CSS variables |
| **Zero-runtime CSS-in-TS** | vanilla-extract, Panda CSS, StyleX | Type-safe tokens, extracted at build time | More build setup |
| **Runtime CSS-in-JS** | styled-components, Emotion | Dynamic styles from props | Runtime cost; poor fit with Server Components; declining |
| **Plain global CSS** | `styles.css` | Simple | Collisions at scale |

Most new React projects choose **Tailwind** or **CSS Modules**, with **CSS custom properties** for theming.

### Tailwind in practice

```tsx
export function Button({ variant = "primary", className, ...props }:
  React.ComponentProps<"button"> & { variant?: "primary" | "secondary" | "danger" }) {
  const base = "inline-flex items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-medium " +
               "transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 " +
               "disabled:opacity-50 disabled:pointer-events-none";
  const variants = {
    primary: "bg-blue-600 text-white hover:bg-blue-700",
    secondary: "bg-gray-100 text-gray-900 hover:bg-gray-200 dark:bg-gray-800 dark:text-gray-100",
    danger: "bg-red-600 text-white hover:bg-red-700",
  };
  return <button className={cn(base, variants[variant], className)} {...props} />;
}
```

`cn` is a helper (`clsx` + `tailwind-merge`) that joins classes and resolves conflicts, so `className="px-8"` passed by a caller overrides `px-4`. Libraries like **cva** (class-variance-authority) or **tailwind-variants** formalize variants.

!!! tip "Extract components, not classes"
    In Tailwind, repetition is solved by making a `<Button>` component, not by inventing CSS classes. The component is the unit of reuse.

## What a design system is

A **design system** is a shared set of decisions and building blocks so that every team builds consistent, accessible UI quickly. It has layers:

```text
  Principles & guidelines      (voice, accessibility standards, when to use what)
          │
  Design tokens                (colors, spacing, typography, radius, shadow, motion)
          │
  Primitives / core components (Button, Input, Checkbox, Dialog, Menu, Tooltip, Tabs)
          │
  Patterns / compositions      (forms, data tables, empty states, page headers)
          │
  Documentation & tooling      (Storybook, Figma library, lint rules, codemods)
```

### Design tokens

**Tokens** are named design decisions. Use two levels:

```css
:root {
  /* Primitive tokens: the raw palette */
  --blue-600: oklch(0.55 0.2 264);
  --gray-50: oklch(0.98 0 0);
  --gray-900: oklch(0.2 0 0);
  --space-1: 0.25rem; --space-2: 0.5rem; --space-4: 1rem; --space-6: 1.5rem;
  --radius-md: 8px;

  /* Semantic tokens: meaning, not color */
  --color-bg: var(--gray-50);
  --color-text: var(--gray-900);
  --color-primary: var(--blue-600);
  --color-danger: oklch(0.58 0.21 27);
  --color-border: oklch(0.88 0 0);
}

[data-theme="dark"] {
  --color-bg: oklch(0.17 0 0);
  --color-text: oklch(0.94 0 0);
  --color-primary: oklch(0.7 0.15 264);
  --color-border: oklch(0.32 0 0);
}
```

Components use **only semantic tokens** (`--color-primary`, never `--blue-600`). Then dark mode, high-contrast mode, or a rebrand is a token change, not a code change. Tokens are often stored in JSON and exported to CSS, Tailwind config, iOS and Android with tools like **Style Dictionary**, and synced with Figma variables.

### Dark mode without a flash

The theme must be applied **before** the first paint, or users see a white flash. Put a tiny blocking script in `<head>` that reads the saved preference (or `prefers-color-scheme`) and sets `data-theme` on `<html>`. Libraries like `next-themes` do this. Also set `color-scheme: light dark` so form controls and scrollbars match.

### Accessible primitives

The hardest part of a design system is behavior: focus traps in dialogs, roving focus in menus, typeahead in selects, collision-aware tooltip positioning, screen reader announcements. Do not write these from scratch. Build on headless libraries: **Radix UI**, **React Aria** (Adobe), **Base UI**, **Ark UI**. **shadcn/ui** gives you copy-paste components built on Radix + Tailwind that you own and customize.

### Component API guidelines

1. **Extend native props**: `Button` accepts everything `<button>` does (`React.ComponentProps<"button">`), spread the rest.
2. **Variants as unions**, not booleans: `variant="danger"` instead of `isDanger isPrimary`.
3. **Composition** for complex components (`<Dialog.Title>`), `asChild` pattern to render as another element (e.g., a Link styled as a Button).
4. **Controlled and uncontrolled** modes for stateful components (`value`/`onValueChange` and `defaultValue`).
5. **Accessible by default**: required `aria-label` for icon-only buttons enforced by types.
6. **No margins on components**: the parent layout decides spacing (use `gap`).

!!! challenge "Checkpoint: tokens and a themed button"
    Define primitive tokens (raw colours) and semantic tokens (`--color-action`, `--color-text`) as CSS variables, build a `Button` with `primary` and `secondary` variants that uses only semantic tokens, and add a dark theme by changing token values. You are ready to continue if switching themes changes the button without editing its CSS.

## Storybook: developing components in isolation

**Storybook** renders each component in each state ("stories") outside your app. It becomes living documentation and a testing surface.

```tsx
// Button.stories.tsx
import type { Meta, StoryObj } from "@storybook/react";
import { Button } from "./Button";

const meta: Meta<typeof Button> = { component: Button, args: { children: "Save" } };
export default meta;
type Story = StoryObj<typeof Button>;

export const Primary: Story = {};
export const Danger: Story = { args: { variant: "danger", children: "Delete" } };
export const Disabled: Story = { args: { disabled: true } };
```

Add-ons run **accessibility checks** (axe) on every story, and **visual regression** tools (Chromatic, Playwright screenshots) catch unintended pixel changes.

## Icons, motion and responsive components

- **Icons**: use an SVG icon library (Lucide, Heroicons) imported per icon (tree-shakeable). Decorative icons get `aria-hidden="true"`; icon-only buttons need `aria-label`.
- **Motion**: CSS transitions for simple states; **Motion** (formerly Framer Motion) for layout and gesture animations; the **View Transitions API** for page transitions. Always respect `prefers-reduced-motion`.
- **Responsive components**: prefer container queries so components adapt to where they are placed.

## Governing a design system at scale

- A small **core team** owns primitives; product teams **contribute** patterns through review.
- **Versioning** with semver and changelogs; **codemods** for breaking changes.
- **Lint rules** that ban raw colors (`#hex`) and raw spacing values in product code.
- **Adoption metrics**: how many screens use the system's components.
- Design and code stay in sync through shared tokens and naming.

## What comes next

A design system makes components consistent, but they also have to be usable by everyone, including keyboard and screen reader users. Chapter 8 covers accessibility in modern web applications, building on the HTML fundamentals from Book 01.

!!! summary "Chapter summary"
    - Tailwind or CSS Modules + CSS variables are the mainstream choices; avoid runtime CSS-in-JS in new apps.
    - A design system = principles + tokens + primitives + patterns + docs.
    - Use primitive and semantic tokens; components use only semantic tokens; themes swap token values.
    - Build primitives on headless accessible libraries; extend native props; variants as unions.
    - Storybook for isolation, docs, a11y checks and visual tests.

!!! exercise "Exercises"
    1. Create a token set (colors, spacing, radius) with light and dark themes and a no-flash theme toggle.
    2. Build `Button`, `Input` and `Dialog` (on Radix or React Aria) using only semantic tokens.
    3. Write Storybook stories for every variant and run the accessibility add-on.

!!! quiz "Quiz"
    1. Why should components use semantic tokens (`--color-danger`) instead of primitive tokens (`--red-600`)?
    2. A component library uses runtime CSS-in-JS. Name two costs compared with Tailwind or CSS Modules.
    3. Your `Button` accepts only `label` and `onClick`. A team needs `type="submit"`, `disabled` and `aria-describedby`. How should the component's props be designed?
    4. Why should reusable components not set their own outer margins?
    5. A colour change in the design system broke 40 screens' appearance. Which tests would have caught it before release?
