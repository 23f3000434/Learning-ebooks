# Accessibility in Modern Web Apps

## Where we are

Book 01, Chapter 1 introduced accessibility through semantic HTML. Single-page applications add new problems: content changes without page loads, custom widgets replace native controls, and focus can get lost. This chapter covers the accessibility tree, the WCAG 2.2 standard, focus management, live regions and how to test accessibility automatically and by hand.

Ideas this chapter uses:

- **Semantic HTML**: elements that carry meaning (`button`, `nav`, `h1`), which browsers expose to assistive technology (Book 01, Chapter 1).
- **Focus**: which element currently receives keyboard input; Tab moves it between focusable elements.
- **Contrast ratio**: a number from 1:1 to 21:1 comparing the brightness of text and background; WCAG requires at least 4.5:1 for normal text.

## The problem

About one in six people worldwide lives with a significant disability (WHO estimates 1.3 billion people), and many more have temporary or situational limitations: a broken arm, bright sunlight on a phone, a noisy train, an old laptop, slow internet, or simply getting older. Users navigate with keyboards, screen readers, voice control, switch devices, screen magnifiers and browser zoom.

Modern apps make this harder than static pages. A React app can render a `<div onClick>` that looks like a button but cannot be reached by keyboard; change the whole page without telling a screen reader; open a modal that keyboard focus escapes from; or show an error that only sighted users notice. Inaccessible products exclude real users, lose customers, and create legal risk — many laws (the ADA in the US, the European Accessibility Act which applies since June 2025, India's Rights of Persons with Disabilities Act and its web guidelines) point to **WCAG** as the standard.

Book 01 covered the HTML fundamentals: semantic elements, labels, alt text and when to use ARIA. This chapter applies them to component-based applications, adds the standard you will be measured against, and shows how to test.

## First principle: assistive technology reads the accessibility tree, not your pixels

The browser builds an **accessibility tree** from your DOM. For each meaningful element it exposes:

| Property | Example | Comes from |
|---|---|---|
| **Role** | button, link, heading (level 2), textbox, dialog, tab | The HTML element, or `role` |
| **Name** | "Save changes", "Search products" | Text content, `<label>`, `alt`, `aria-label`, `aria-labelledby` |
| **State / value** | pressed, expanded, checked, invalid, selected, "42" | Native state, or `aria-*` attributes |
| **Description** | "Must be at least 8 characters" | `aria-describedby` |

A screen reader announces "Save changes, button". Voice control users say "click Save changes". If your element has no role or no name, it does not exist for them. **Styling changes what sighted users see; only semantics change what the accessibility tree says.** You can inspect the tree in Chrome DevTools (Elements → Accessibility pane, or enable the full-page accessibility tree view) and in Firefox's Accessibility Inspector.

## WCAG 2.2: the standard

The **Web Content Accessibility Guidelines** are organized under four principles, **POUR**:

| Principle | Meaning | Examples |
|---|---|---|
| **Perceivable** | Users can perceive the content | Text alternatives, captions, contrast, content that reflows when zoomed |
| **Operable** | Users can operate the interface | Keyboard access, enough time, no seizure-inducing flashes, visible focus, large enough targets |
| **Understandable** | Content and behavior are predictable | Clear labels, helpful errors, consistent navigation, page language set |
| **Robust** | Works with current and future assistive tech | Valid roles, names and states; status messages exposed |

Each success criterion has a level: **A** (minimum), **AA** (the usual legal and contractual target), **AAA** (enhanced). Aim for **WCAG 2.2 AA**.

Key AA numbers to remember:

| Requirement | Value |
|---|---|
| Text contrast | **4.5:1** for normal text; **3:1** for large text (about 24 px, or 18.66 px bold) |
| Non-text contrast (input borders, icons, focus indicators) | **3:1** against adjacent colors |
| Reflow | Usable at **320 CSS px** wide (equivalent to 400% zoom) without two-dimensional scrolling |
| Text spacing | No loss of content when users increase line height, letter and word spacing |
| Target size (new in 2.2) | Click/tap targets at least **24 × 24 CSS px** (or enough spacing) |
| Focus not obscured (new in 2.2) | A focused element is not completely hidden by sticky headers, cookie banners or chat widgets |
| Dragging movements (new in 2.2) | Anything done by dragging also works with single clicks (e.g., "move up/down" buttons for a sortable list) |
| Accessible authentication (new in 2.2) | No cognitive tests (memorizing, transcribing) to log in; allow paste and password managers |
| Redundant entry, consistent help (new in 2.2, level A) | Do not make users re-enter information already given; keep help links in a consistent place |

## Semantic components in React

JSX is HTML. The fastest accessibility win is using the right element:

```tsx
// ❌ Looks like a button, but: not focusable, no role, no Enter/Space,
//    invisible to assistive technology
<div className="btn" onClick={save}>Save</div>

// ✅ Focusable, announced as a button, works with Enter and Space, can be disabled
<button type="button" onClick={save}>Save</button>

// ❌ A "link" that navigates with onClick: no right-click/open in new tab, wrong role
<span onClick={() => router.push("/orders")}>Orders</span>

// ✅ Links navigate, buttons act
<Link href="/orders">Orders</Link>
```

| Need | Use |
|---|---|
| Performs an action | `<button>` |
| Goes to a URL | `<a href>` / framework `Link` |
| Page regions | `<header>`, `<nav>`, `<main>` (one per page), `<aside>`, `<footer>` |
| Structure | One `<h1>` per page, then `<h2>`, `<h3>` in order — screen reader users jump between headings |
| Lists of things | `<ul>`/`<ol>` (announced as "list, 12 items") |
| Tabular data | `<table>` with `<th scope>` and `<caption>` |
| Toggle | `<button aria-pressed>` or a checkbox/switch |
| Show/hide section | `<details>`/`<summary>`, or a button with `aria-expanded` and `aria-controls` |
| Modal | `<dialog>` opened with `showModal()` |

### Names for everything interactive

```tsx
// Icon-only buttons need an accessible name
<button type="button" aria-label="Close dialog" onClick={onClose}>
  <XIcon aria-hidden="true" />          {/* decorative icon hidden from the tree */}
</button>

// Make it impossible to forget, with types
type IconButtonProps = React.ComponentProps<"button"> & {
  label: string;
  icon: React.ReactNode;
};
export function IconButton({ label, icon, ...rest }: IconButtonProps) {
  return <button type="button" aria-label={label} {...rest}>{icon}</button>;
}

// Images: describe meaning, not appearance; empty alt for decoration
<img src={product.imageUrl} alt={product.name} />
<img src="/divider.svg" alt="" />

// Repeated "Edit" buttons need context
<button aria-label={`Edit ${order.number}`}>Edit</button>
```

### Forms

Chapter 4 showed accessible form fields: a `<label>` for every input (connected with `useId`), errors linked with `aria-describedby` and marked with `aria-invalid`, focus moved to the first invalid field after a failed submit, and `autoComplete` attributes so browsers and password managers can fill fields. Also: never use placeholder text as the only label, mark required fields in text (not only with color or an asterisk), and group related radio buttons in a `<fieldset>` with a `<legend>`.

## Keyboard access and focus management

Every action must work with the keyboard alone: **Tab / Shift+Tab** to move between controls, **Enter** to activate links and buttons, **Space** for buttons and checkboxes, **Escape** to close, **arrow keys** inside composite widgets (tabs, menus, listboxes, radio groups).

### Visible focus

```css
/* Never remove outlines without a replacement.
   :focus-visible shows the ring for keyboard users, not on mouse click. */
:focus-visible {
  outline: 3px solid var(--color-focus);   /* 3:1 contrast against the background */
  outline-offset: 2px;
}

/* Keep focused elements visible under sticky headers (WCAG 2.2 Focus Not Obscured) */
html { scroll-padding-top: 5rem; }
```

### Rules for `tabIndex`

- `tabIndex={0}`: add a custom element to the natural tab order (only for custom widgets).
- `tabIndex={-1}`: focusable by script but not by Tab (headings you move focus to, inactive tabs).
- **Never use positive values** — they break the natural order.
- The visual order should match the DOM order; avoid reordering with CSS (`order`, `flex-direction: row-reverse`) when it changes reading order.

### Skip link

```tsx
// First element in the layout: lets keyboard users jump past the navigation
<a href="#main" className="skip-link">Skip to main content</a>
<Header />
<main id="main" tabIndex={-1}>{children}</main>
```

```css
.skip-link { position: absolute; left: 1rem; top: -100px; }
.skip-link:focus { top: 1rem; }            /* appears only when focused */
```

### Focus on client-side navigation

In a multi-page site the browser resets focus and the screen reader announces the new page. In a single-page app nothing happens unless you do it: the content changes silently.

- **Next.js** includes a route announcer that reads the new page's title after client navigation — so give every page a unique, descriptive `<title>` (via `metadata`).
- In other SPAs (React Router, custom routers), update `document.title` and move focus to the new page's `<h1>` (with `tabIndex={-1}`) or to `<main>` after navigation:

```tsx
// Call once in the root layout (which stays mounted across routes)
function useFocusOnRouteChange() {
  const { pathname } = useLocation();
  const previous = useRef(pathname);
  useEffect(() => {
    if (previous.current === pathname) return;        // first page load: leave focus alone
    previous.current = pathname;
    const main = document.querySelector<HTMLElement>("main");
    const target = main?.querySelector<HTMLElement>("h1") ?? main;
    target?.setAttribute("tabindex", "-1");           // focusable by script, not by Tab
    target?.focus();
  }, [pathname]);
}
```

### Focus when content appears and disappears

| Situation | Where focus goes |
|---|---|
| Modal opens | Into the dialog (first field, or the dialog title) |
| Modal closes | Back to the button that opened it |
| Item deleted from a list | The next item, the previous item, or the list heading — never lost to `<body>` |
| Inline edit saved | Back to the "Edit" button or the updated value |
| Form submitted with errors | The first invalid field (or an error summary at the top) |
| "Load more" clicked | The first newly loaded item |

### Modals with the native dialog element

```tsx
function ConfirmDialog({ open, title, children, onConfirm, onClose }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();

  useEffect(() => {
    const dialog = ref.current!;
    // focus moves in; rest of page becomes inert
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();       // browsers return focus to the opener
  }, [open]);

  return (
    <dialog ref={ref} aria-labelledby={titleId} onClose={onClose}>  {/* Esc fires close */}
      <h2 id={titleId}>{title}</h2>
      {children}
      <button type="button" onClick={onClose}>Cancel</button>
      <button type="button" onClick={onConfirm}>Confirm</button>
    </dialog>
  );
}
```

`showModal()` gives you most of what used to require a library: the rest of the page is inert (not clickable or focusable), Escape closes it, and it renders on the top layer above everything. Verify focus return in the browsers you support, and test with a screen reader.

### Composite widgets: roving tabindex

Widgets such as tabs, toolbars, menus and radio groups are **one Tab stop**; arrow keys move between their items. The pattern is called **roving tabindex**: the active item has `tabIndex={0}`, all others `-1`.

```tsx
type Tab = { id: string; label: string; content: React.ReactNode };

export function Tabs({ label, tabs }: { label: string; tabs: Tab[] }) {
  const [active, setActive] = useState(0);
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);
  const baseId = useId();

  const onKeyDown = (e: React.KeyboardEvent) => {
    const last = tabs.length - 1;
    const keyToIndex: Record<string, number> = {
      ArrowRight: active === last ? 0 : active + 1,
      ArrowLeft: active === 0 ? last : active - 1,
      Home: 0,
      End: last,
    };
    const next = keyToIndex[e.key];
    if (next === undefined) return;
    e.preventDefault();
    setActive(next);
    tabRefs.current[next]?.focus();
  };

  return (
    <div>
      <div role="tablist" aria-label={label} onKeyDown={onKeyDown}>
        {tabs.map((tab, i) => (
          <button
            key={tab.id}
            ref={(el) => { tabRefs.current[i] = el; }}
            type="button"
            role="tab"
            id={`${baseId}-tab-${i}`}
            aria-selected={i === active}
            aria-controls={`${baseId}-panel-${i}`}
            tabIndex={i === active ? 0 : -1}
            onClick={() => setActive(i)}
          >
            {tab.label}
          </button>
        ))}
      </div>
      {tabs.map((tab, i) => (
        <div key={tab.id} role="tabpanel" id={`${baseId}-panel-${i}`}
             aria-labelledby={`${baseId}-tab-${i}`} hidden={i !== active} tabIndex={0}>
          {tab.content}
        </div>
      ))}
    </div>
  );
}
```

Writing this teaches you the pattern. In production, use a headless library (**Radix UI**, **React Aria**, **Base UI**, **Ark UI**; Chapter 7) that implements the **WAI-ARIA Authoring Practices** keyboard behavior for menus, comboboxes, date pickers and the like, which are much harder to get right.

!!! challenge "Checkpoint: keyboard-only pass"
    Use one of your own pages with only the keyboard: Tab through everything, open and close any menu or dialog, and submit a form with an error. You are ready to continue if focus is always visible, never gets lost (for example on `<body>` after closing a dialog), and returns to the button that opened the dialog.

## Announcing dynamic changes: live regions

When something changes without a page load — "Saved", "3 results found", "Item added to cart", a toast, an AI response finishing — screen reader users will not notice unless you announce it. A **live region** is an element whose content changes are read aloud.

```tsx
// Mount ONE announcer in the root layout:
// a live region must already exist before its content changes
const AnnounceContext = createContext<(message: string) => void>(() => {});
export const useAnnounce = () => useContext(AnnounceContext);

export function AnnouncerProvider({ children }: { children: React.ReactNode }) {
  const [message, setMessage] = useState("");
  const announce = useCallback((text: string) => {
    // clear first so the same text is re-announced
    setMessage("");
    setTimeout(() => setMessage(text), 100);
  }, []);
  return (
    <AnnounceContext.Provider value={announce}>
      {children}
      <div role="status" aria-live="polite" className="sr-only">{message}</div>
    </AnnounceContext.Provider>
  );
}

// usage
const announce = useAnnounce();
await addToCart(product.id);
announce(`${product.name} added to cart. ${count} items in cart.`);
```

```css
/* Visually hidden but available to screen readers */
.sr-only {
  position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px;
  overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0;
}
```

| Politeness | Use for |
|---|---|
| `aria-live="polite"` / `role="status"` | Most updates: saved, results count, loading finished |
| `aria-live="assertive"` / `role="alert"` | Urgent and rare: session expiring, payment failed |

Do not announce every keystroke or every streamed token: for a streaming AI answer, mark the response container `aria-busy="true"` while streaming, then announce once when it finishes ("Response ready").

## Visual design: color, motion and zoom

- **Contrast**: build accessible colors into design tokens (Chapter 7) and check pairs with a contrast checker; dark mode needs its own check.
- **Do not rely on color alone**: pair red/green with icons or text ("Error:", "✓ Paid").
- **Respect user preferences**:

```css
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: 0.01ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: 0.01ms !important;
    scroll-behavior: auto !important;
  }
}

/* Windows High Contrast and similar modes replace your colors;
   keep borders and outlines meaningful */
@media (forced-colors: active) {
  .card { border: 1px solid CanvasText; }
}
```

- **Zoom and reflow**: use `rem` for font sizes, avoid fixed heights on text containers, never disable zoom (`user-scalable=no`), and test at 200% and 400%.
- **Target size**: at least 24 × 24 CSS px; 44 × 44 is a comfortable goal for touch.
- **Motion and time**: provide pause controls for carousels and auto-playing media; avoid content that flashes more than three times per second; let users extend timeouts.
- **Media**: captions for video, transcripts for audio, no auto-playing sound.

## Common components: an accessibility checklist

| Component | Must have |
|---|---|
| Button / icon button | Real `<button>`, accessible name, visible focus, 24 px+ target |
| Link | Real `<a href>`, descriptive text (not "click here"), indication when it opens a new tab |
| Form field | Label, hint and error via `aria-describedby`, `aria-invalid`, `autoComplete`, focus first error |
| Modal | `<dialog>` + `showModal()`, labelled by its title, Escape closes, focus returns to opener |
| Menu / dropdown | Button with `aria-expanded`; arrow keys inside; Escape closes and returns focus (use a library) |
| Tabs | `tablist` / `tab` / `tabpanel`, `aria-selected`, roving tabindex |
| Toast / notification | Live region; long enough to read; not the only place important errors appear |
| Autocomplete | WAI-ARIA combobox pattern (Book 03 Chapter 6) |
| Data table | `<table>`, `<th scope>`, `<caption>`; sortable headers as buttons with `aria-sort` |
| Loading state | `aria-busy` on the region; announce completion; skeletons hidden from the tree |
| Infinite scroll | A "Load more" button alternative; footer content still reachable; announce new items count |
| Drag and drop | A non-drag alternative (buttons or a menu: "Move up", "Move to…") |
| Charts | Text summary or data table alternative; patterns as well as colors |

## Testing accessibility

Automated tools catch only about 30–40% of issues. Combine four layers:

**1. Linting while you type**: `eslint-plugin-jsx-a11y` flags missing `alt`, click handlers on non-interactive elements, invalid ARIA and more.

**2. Component tests**: query like a user (Chapter 9). If `getByRole("button", { name: "Save" })` cannot find your button, assistive technology probably cannot either. Add axe:

```typescript
// In the Vitest setup file:
//   import * as matchers from "vitest-axe/matchers"; expect.extend(matchers);
import { render } from "@testing-library/react";
import { axe } from "vitest-axe";

it("signup form has no detectable accessibility violations", async () => {
  const { container } = render(<SignupForm />);
  expect(await axe(container)).toHaveNoViolations();
});
```

**3. End-to-end checks on real pages**, in CI:

```typescript
import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

test("checkout is accessible", async ({ page }) => {
  await page.goto("/checkout");
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
    .analyze();
  expect(results.violations).toEqual([]);
});

test("checkout works with the keyboard only", async ({ page }) => {
  await page.goto("/checkout");
  await page.keyboard.press("Tab");                                  // skip link first
  await expect(page.getByRole("link", { name: "Skip to main content" })).toBeFocused();
  await page.getByLabel("Email").fill("asha@example.com");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Payment" })).toBeVisible();
});
```

**4. Manual testing** (15 minutes per feature catches most of what tools miss):

| Test | How |
|---|---|
| Keyboard only | Unplug the mouse: can you reach, see (focus ring) and operate everything, and never get trapped? |
| Screen reader | **VoiceOver** on macOS/iOS (Cmd+F5), **NVDA** on Windows (free), **TalkBack** on Android. Navigate by headings and landmarks; complete the main task |
| Zoom | 200% and 400% browser zoom; 320 px wide viewport |
| Contrast and color | Contrast checker on text and UI; grayscale view to spot color-only meaning |
| Reduced motion | Turn on the OS setting and reload |
| Lighthouse / axe DevTools | A quick scan of each page |

## Making it part of the process

- **Design**: accessible color tokens, focus styles and target sizes in the design system; designs annotate heading levels, landmarks, tab order and alt text.
- **Definition of done**: keyboard-operable, labelled, contrast checked, axe passing, tested with one screen reader for new interactive components.
- **Code review**: check semantics first ("why is this a `div`?").
- **CI**: jsx-a11y lint and axe tests fail the build.
- **Users**: include people with disabilities in user research; publish an accessibility statement with a contact for reporting problems.
- **Fix the system, not only the instance**: if one dialog is broken, fix the shared `Dialog` component.

## Common mistakes

| Mistake | Better |
|---|---|
| `<div onClick>` for buttons and links | `<button>` and `<a href>` |
| `outline: none` with no replacement | `:focus-visible` styles with good contrast |
| Placeholder as label | A visible `<label>` |
| ARIA added to fix non-semantic HTML (`role="button"` on a div, then missing keyboard support) | Native elements; ARIA only where HTML has no equivalent |
| `aria-label` that contradicts visible text | Accessible name should contain the visible label (voice control users say what they see) |
| Hiding content with `display: none` when it should be read, or leaving decorative icons exposed | `.sr-only` for screen-reader-only text; `aria-hidden="true"` for decoration |
| Route changes announced to nobody | Unique titles; route announcer or move focus to `<h1>` |
| Focus lost after deleting or closing | Move focus deliberately |
| Toasts as the only error feedback | Inline errors near the field plus a live announcement |
| Relying only on automated tools | Add keyboard and screen reader checks |

## What comes next

You now know how to make interfaces that work for everyone. To keep them working as code changes, you need automated tests. Chapter 9 covers testing frontend applications, where querying by role and label doubles as an accessibility check.

!!! summary "Chapter summary"
    - Assistive technology reads the accessibility tree: every interactive element needs the right role, a name, and correct state.
    - Target WCAG 2.2 AA: 4.5:1 text contrast, 3:1 UI contrast, reflow at 320 px, 24 px targets, visible and unobscured focus, alternatives to dragging.
    - Use native elements first (`button`, `a`, `dialog`, headings, landmarks); ARIA only to fill gaps.
    - Manage focus deliberately in SPAs: route changes, modals, deletions, errors; use roving tabindex in composite widgets and headless libraries for complex ones.
    - Announce dynamic changes with one polite live region; respect reduced motion, forced colors and zoom.
    - Test in four layers: lint, component tests with axe, Playwright with axe and keyboard flows, and manual keyboard + screen reader passes.

!!! exercise "Exercises"
    1. Open the accessibility tree in DevTools for a page you built. Find three elements with a missing or poor accessible name and fix them.
    2. Complete your app's main flow with only the keyboard, then with VoiceOver or NVDA. Write down every problem and fix the top three.
    3. Build the `Tabs` component above, then replace it with a Radix or React Aria version. Compare the keyboard behavior.
    4. Add `eslint-plugin-jsx-a11y`, a `vitest-axe` component test, and an `@axe-core/playwright` test to CI.
    5. Add the announcer to your app and use it for "saved", "added to cart" and search result counts.

!!! quiz "Quiz"
    1. Grey text `#9ca3af` on white has a contrast of about 2.5:1. Does it pass WCAG AA for body text? What about `#595959` at about 7:1?
    2. A modal dialog opens. List the four focus behaviours it must implement.
    3. A "Saved" toast appears after saving, but screen reader users never hear it. Why, and what is the fix?
    4. A custom dropdown is built from `div`s with click handlers. Which three things from the "name, role, state" model are missing, and what is the simplest fix?
    5. A route change in an SPA leaves focus on the clicked link, which is no longer on the page. What should happen instead?
