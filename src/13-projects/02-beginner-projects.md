# Beginner Projects (1–3)

## Where we are

Chapter 1 set the method. These three projects apply Book 00 and Book 01: semantic, accessible HTML and responsive CSS (Project 1), JavaScript with the DOM, events and storage (Project 2), and typed, validated asynchronous data fetching (Project 3, which extends the Book 01, Chapter 11 project).

Ideas this chapter uses:

- **Semantic HTML and accessibility**: correct elements, labels and keyboard support (Book 01, Chapter 1).
- **State → render**: keep state in one place and rebuild the view from it (Book 01, Chapter 7).
- **Request states**: loading, empty, error and success (Book 01, Chapters 6 and 9).

## Project 1: Accessible Portfolio Site

### Goal

A personal site that presents you and your projects, built with semantic HTML and modern CSS only — no framework. It is your home on the internet and a showcase of fundamentals that many developers skip.

### You will learn

Semantic HTML, accessibility, responsive layout with Flexbox and Grid, CSS custom properties, dark mode, image optimization, deployment with a custom domain and HTTPS, Lighthouse.

### Scope

| MVP | Stretch |
|---|---|
| Home (intro, photo, links), Projects (cards with image, description, tech, links), About, Contact (mailto or form service) | Blog with Markdown (static site generator such as Astro or Eleventy), project detail pages |
| Responsive from 320 px to wide screens | Dark/light theme toggle remembered in localStorage |
| Keyboard accessible, good contrast, alt text | Subtle animations respecting `prefers-reduced-motion` |
| Deployed with a custom domain and HTTPS | Open Graph images for link previews |

### The hard parts

**Layout without fighting CSS.** Use Grid for page structure and card grids, Flexbox for rows of items:

```css
:root { --space: clamp(1rem, 2vw, 1.5rem); --max: 72rem; --accent: #2f5bea; }
.container { max-width: var(--max); margin-inline: auto; padding-inline: var(--space); }
.projects  { display: grid; gap: var(--space);
             grid-template-columns: repeat(auto-fill, minmax(min(100%, 18rem), 1fr)); }
@media (prefers-color-scheme: dark) { :root { --bg: #0f1115; --fg: #e8eaf0; } }
```

**Images.** Serve modern formats (AVIF/WebP) with `<picture>`, set `width`/`height` to prevent layout shift, `loading="lazy"` below the fold.

**Accessibility.** One `<h1>` per page and logical heading order; landmarks (`<header>`, `<nav>`, `<main>`, `<footer>`); a "skip to content" link; visible focus styles; descriptive link text ("View Campus Events source code", not "click here").

### Milestones

1. Content first: write your text and gather project screenshots.
2. Semantic HTML for all pages, no CSS.
3. Layout and typography; then responsive checks at 320, 768, 1280 px.
4. Accessibility pass (axe DevTools, keyboard only, screen reader on the home page).
5. Deploy (Netlify, Vercel, Cloudflare Pages or GitHub Pages) with a custom domain.

### Definition of done

Lighthouse ≥ 95 in all categories on mobile; zero axe violations; works without JavaScript; HTML validates.

### Talking points

How you structured CSS; how you ensured accessibility; image optimization and its effect on LCP.

---

!!! challenge "Checkpoint: ship Project 1"
    Finish Project 1 and deploy it. You are ready to continue if Lighthouse accessibility and performance scores are both at least 95 on mobile, the site works with keyboard only, and the README includes a screenshot and the scores.

## Project 2: Task Manager in Plain JavaScript

### Goal

A task manager with projects, due dates, filters and drag-to-reorder, built with **no framework**. You will understand what frameworks do for you by doing it yourself.

### You will learn

DOM manipulation, events and delegation, state management, rendering from state, localStorage, modules, dates, accessibility for interactive widgets, unit testing.

### Scope

| MVP | Stretch |
|---|---|
| Add, edit, complete, delete tasks | Drag-and-drop reordering (with keyboard alternative) |
| Projects/lists; due dates; priority | Recurring tasks |
| Filters: all, active, completed, overdue; search | Offline-first with IndexedDB; export/import JSON |
| Persist in localStorage | Sync to a backend later (Project 4) |

### The hard parts

**Render from a single source of truth.** Keep state in one object, change it only through functions, and re-render from state — the core idea behind React.

```javascript
// state.js
let state = { tasks: [], filter: "all", query: "" };
const listeners = new Set();

export const getState = () => state;
export function setState(update) {
  state = { ...state, ...update(state) };
  localStorage.setItem("tasks", JSON.stringify(state.tasks));
  listeners.forEach((fn) => fn(state));
}
export const subscribe = (fn) => (listeners.add(fn), () => listeners.delete(fn));

export const addTask = (title, dueDate) =>
  setState((s) => ({ tasks: [...s.tasks, { id: crypto.randomUUID(), title, dueDate, done: false }] }));
export const toggleTask = (id) =>
  setState((s) => ({ tasks: s.tasks.map((t) => (t.id === id ? { ...t, done: !t.done } : t)) }));
```

**Event delegation.** One listener on the list instead of one per task:

```javascript
list.addEventListener("click", (e) => {
  const item = e.target.closest("[data-id]");
  if (!item) return;
  if (e.target.matches(".toggle")) toggleTask(item.dataset.id);
  if (e.target.matches(".delete")) deleteTask(item.dataset.id);
});
```

**Safe rendering.** Use `textContent` (or build elements) for task titles — never `innerHTML` with user text (XSS, Book 09).

**Dates.** Store ISO date strings; compare dates in the user's time zone; use `Intl.DateTimeFormat` for display.

### Milestones

1. State module with unit tests (Vitest) for add/toggle/delete/filter.
2. Rendering and events; persistence.
3. Projects, due dates, filters, search.
4. Accessibility: proper form labels, buttons, focus management after delete, announcements with `aria-live`.
5. Deploy as a static site.

### Definition of done

Unit tests for all state functions; works fully with keyboard; survives page reload; no `innerHTML` with user data.

### Talking points

Why render-from-state; event delegation; how you would migrate it to React and what React would simplify.

---

## Project 3: Weather and Air-Quality Dashboard

### Goal

A dashboard showing current weather, a 7-day forecast and air quality for searched cities and the user's location, using free public APIs (for example Open-Meteo, which needs no API key).

### You will learn

`fetch` and async/await, API documentation, loading and error states, debouncing, caching, geolocation, charts, TypeScript, Vite.

### Scope

| MVP | Stretch |
|---|---|
| City search with autocomplete (geocoding API) | Hourly temperature and AQI charts |
| Current conditions + 7-day forecast | Compare two cities side by side |
| Use my location (Geolocation API, with permission handling) | Installable PWA with offline last-known data |
| Units toggle (°C/°F); recent searches saved | Weather alerts |

### The hard parts

**Debounced search with cancellation** so typing "Bengaluru" does not fire nine requests, and stale responses never overwrite newer ones:

```typescript
let controller: AbortController | undefined;
let timer: number | undefined;

input.addEventListener("input", () => {
  clearTimeout(timer);
  timer = window.setTimeout(async () => {
    controller?.abort();                         // cancel the previous request
    controller = new AbortController();
    const q = input.value.trim();
    if (q.length < 2) return renderSuggestions([]);
    try {
      const res = await fetch(`https://geocoding-api.open-meteo.com/v1/search?name=${encodeURIComponent(q)}&count=5`,
                              { signal: controller.signal });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      renderSuggestions((await res.json()).results ?? []);
    } catch (e) {
      if ((e as Error).name !== "AbortError") renderError("Could not search cities. Try again.");
    }
  }, 300);
});
```

**All the states**: loading skeletons, empty results ("No city named 'Xyz'"), network errors with retry, permission denied for geolocation.

**Caching**: keep responses in memory (and sessionStorage) for 10 minutes keyed by coordinates to avoid repeated calls.

**Accessible autocomplete**: follow the ARIA combobox pattern (arrow keys, Enter, Escape, `aria-activedescendant`), or use a well-tested component.

### Definition of done

TypeScript strict; all error states handled; Lighthouse ≥ 90; keyboard-usable autocomplete; deployed.

### Talking points

Race conditions and AbortController; debouncing; designing loading and error states; API rate limits and caching.

## What comes next

The beginner projects ran only in the browser. Chapter 3's intermediate projects add a backend, a database, authentication and payments (Books 02 and 05).

!!! summary "Chapter summary"
    - Project 1 proves HTML/CSS fundamentals, accessibility and performance.
    - Project 2 teaches state, rendering, events and safe DOM updates without a framework.
    - Project 3 teaches async data fetching, cancellation, debouncing, caching and UI states.

!!! quiz "Quiz"
    1. In Project 2, tasks are stored in `localStorage`. How do you handle a stored format change between versions?
    2. What is the minimum keyboard support a task list needs?
    3. In Project 3, the API sometimes fails. Which states and actions must the UI offer?
    4. Why use event delegation for the task list?
    5. Which numbers would you put in Project 1's README to show quality?
