# Design Systems, Tokens and Working with Designers in Figma

## The problem

A product with 40 screens built by 8 engineers over two years has 23 shades of grey, 14 button styles and 5 different date pickers. Each new screen takes longer because every visual decision is made again, and fixing an accessibility problem in "the button" means finding all 14. Design systems solve this by turning design decisions into shared, versioned, reusable assets in both design files and code. Engineers who can build and use them — and who can read Figma files accurately — become force multipliers for their teams.

## First principle: a design system encodes design decisions once — as tokens, components, patterns and guidelines shared between design tools and code — so that teams compose consistent, accessible interfaces instead of re-deciding them

## Layers of a design system

```text
principles & guidelines     (when to use what, voice and tone, accessibility rules)
patterns                    (forms, empty states, error handling, navigation, data tables)
components                  (Button, TextField, Select, Dialog, Toast, Table, DatePicker)
tokens                      (colour, typography, spacing, radius, elevation, motion — named values)
```

Well-known public examples to study include Material Design (Google), Carbon (IBM), Polaris (Shopify), Primer (GitHub), Fluent (Microsoft), Atlassian Design System, GOV.UK Design System (excellent for accessible forms) and Apple's Human Interface Guidelines.

## Design tokens

**Tokens** are named design decisions stored in a platform-agnostic format and transformed into CSS variables, Tailwind configuration, iOS and Android resources, and Figma variables. A common structure has three tiers:

```json
{
  "color": {
    "blue":    { "600": { "$value": "#2563eb", "$type": "color" }, "700": { "$value": "#1d4ed8", "$type": "color" } },
    "gray":    { "50":  { "$value": "#f9fafb", "$type": "color" }, "900": { "$value": "#111827", "$type": "color" } }
  },
  "semantic": {
    "color": {
      "action-primary":       { "$value": "{color.blue.600}" },
      "action-primary-hover": { "$value": "{color.blue.700}" },
      "text-default":         { "$value": "{color.gray.900}" },
      "surface-default":      { "$value": "{color.gray.50}" }
    }
  },
  "component": {
    "button": { "primary-bg": { "$value": "{semantic.color.action-primary}" } }
  }
}
```

1. **Primitive tokens**: the raw palette and scales (`blue.600`, `space.4`).
2. **Semantic tokens**: purpose and role (`action-primary`, `text-muted`, `border-danger`). Components use these.
3. **Component tokens** (optional): per-component overrides.

Semantic tokens make **theming** a matter of remapping. Dark mode, high-contrast mode or a white-label brand changes which primitives the semantic tokens point to, and no component changes. The **W3C Design Tokens Community Group format** (`$value`, `$type`, aliases in braces; first stable version published in 2025) is supported by Style Dictionary, Tokens Studio and Figma variables export.

```js
// style-dictionary config: tokens.json → CSS variables, TS constants, Android XML, iOS Swift
export default {
  source: ["tokens/**/*.json"],
  platforms: {
    css: { transformGroup: "css", buildPath: "dist/css/", files: [{ destination: "tokens.css", format: "css/variables" }] },
    ts:  { transformGroup: "js",  buildPath: "dist/ts/",  files: [{ destination: "tokens.ts",  format: "javascript/es6" }] },
  },
};
```

```css
/* generated */
:root { --semantic-color-action-primary: #2563eb; --semantic-color-text-default: #111827; }
[data-theme="dark"] { --semantic-color-action-primary: #60a5fa; --semantic-color-text-default: #f3f4f6; }
```

## Components

A design-system component is a product. It needs:

- **A clear API**: variants (`primary | secondary | ghost | danger`), sizes, states, composition slots, and the props users need. It should not mirror every CSS property.
- **All states**: default, hover, focus-visible, active, disabled, loading, error, selected.
- **Accessibility built in**: semantics, keyboard support, focus management and ARIA, so that every consumer gets them for free. Build on headless, accessible primitives (Radix UI, React Aria, Ark UI, Headless UI) instead of re-implementing complex widgets such as comboboxes, menus and dialogs (Book 02, Chapter 7).
- **Documentation**: usage guidelines (when to use and when not to), live examples, props tables, accessibility notes, and the do's and don'ts.
- **Tests**: unit and interaction tests, visual regression tests (Chromatic, Playwright screenshots, Percy), and automated accessibility checks (axe in Storybook).

```tsx
type ButtonProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  size?: "sm" | "md" | "lg";
  loading?: boolean;
};

export function Button({ variant = "primary", size = "md", loading = false, disabled, children, ...rest }: ButtonProps) {
  return (
    <button
      className={buttonStyles({ variant, size })}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...rest}
    >
      {loading && <Spinner aria-hidden className="mr-2" />}
      {children}
    </button>
  );
}
```

**Storybook** is the standard workshop for developing, documenting and testing components in isolation. Each story is a state, and stories double as visual and interaction test cases.

### Versioning and adoption

- Publish the system as a versioned package with semantic versioning, a changelog and codemods for breaking changes (Book 27, Chapter 6).
- Measure adoption: what share of buttons in the codebase come from the system? Scan for raw colour values and one-off components with lint rules (for example ESLint rules banning hex colours and arbitrary Tailwind values outside tokens).
- Run it as a product for internal customers: office hours, contribution guidelines, and a process for proposing new components ("is this pattern used in at least three places?").

## Working in Figma as an engineer

Figma is the dominant interface-design tool. Engineers should be able to read designs accurately and give useful feedback.

### Reading a design

- **Dev Mode** shows measurements, spacing, typography and colour values. When the design file uses them, it shows **variables and tokens** (for example `semantic/action-primary`) instead of raw hex values. Use the token names, never the raw values.
- **Auto layout** in Figma corresponds to Flexbox: direction, gap, padding, alignment, and hug or fill sizing. A frame using auto layout with `gap: 16` and `padding: 24` translates directly to CSS.
- **Components and variants** in Figma should match code components one to one. **Code Connect** links Figma components to code snippets, so Dev Mode shows the real component usage (`<Button variant="primary">`) instead of generated CSS.
- Check the **component properties** panel for which variant and state is used, and look for frames covering the other states: hover, error, empty, loading.
- Inspect **constraints and responsive behaviour**: designs are drawn at fixed widths, so ask how they adapt between breakpoints if this is not shown.

### Giving design feedback early

Engineers see constraints that designers may not:

- **Missing states**: "What does this look like with 0 items, 500 items, a 60-character name, a slow network, an error?"
- **Data reality**: "Product names can be 200 characters. Prices can have 7 digits. Some users have no avatar."
- **Feasibility and cost**: "This custom scroll animation will cost two weeks and hurt performance on low-end phones. The system's standard transition would take an hour."
- **Accessibility**: contrast failures, focus order, missing labels, touch targets (Chapter 3 and Book 01).
- **Consistency**: "We already have a component for this. Can we use it?"

### Handoff is a conversation, not a file

The most effective teams avoid "throw it over the wall" handoffs:

- Engineers join design reviews early.
- Designers review implemented UI in staging, ideally through visual review tools or deploy previews on each PR (Vercel and Netlify previews, Chromatic).
- Both work from the same tokens and components.
- Small discrepancies are fixed quickly in pairing sessions rather than through long ticket threads.

## Prototyping and design engineering

- **Fidelity levels**: sketches (minutes, for exploring ideas), wireframes (structure and flow), high-fidelity mock-ups (visual design), interactive prototypes (Figma prototypes for usability tests), and **code prototypes** for interactions that static tools cannot express, such as real data, complex animation and performance-sensitive interactions.
- **Design engineers** work at the boundary. They build design-system components, prototypes in code and polished interactions, and they are increasingly valued in product companies (Vercel, Linear, Stripe).
- **AI-assisted tools** generate UI from prompts or screenshots, for example v0, Figma's AI features and Claude artifacts. They speed up exploration and scaffolding. Their output still needs review against the design system, accessibility requirements, real data and all states (Book 11).

!!! summary "Chapter summary"
    - Design systems layer principles, patterns, components and tokens so that decisions are made once and reused.
    - Tokens in three tiers (primitive, semantic, component) in the W3C DTCG format, transformed by Style Dictionary into CSS, TypeScript and native resources, make theming a remapping.
    - Components need clear APIs, every state, built-in accessibility (headless primitives), documentation, and unit, visual and accessibility tests in Storybook.
    - Version and measure adoption, enforce tokens with lint rules, and run the system as an internal product.
    - Read Figma via Dev Mode, variables, auto layout (= Flexbox), component variants and Code Connect; give early feedback on states, data, feasibility, accessibility and consistency; treat handoff as continuous collaboration.
    - Choose prototype fidelity by question; design engineers and AI tools speed exploration but outputs need design-system and accessibility review.

!!! exercise "Exercises"
    1. Define primitive and semantic tokens for colour, spacing and typography in DTCG JSON and generate CSS variables with Style Dictionary, including a dark theme.
    2. Build a Button, TextField and Dialog in Storybook on top of Radix UI or React Aria, with stories for every state and axe checks.
    3. Add a lint rule that forbids raw hex colours outside the token package and fix the violations in a codebase.
    4. Take a Figma community design file and implement one screen using its variables and auto-layout values exactly; list every missing state you had to invent.
    5. Write a "missing states and data edge cases" checklist and use it to review a design before implementation.
