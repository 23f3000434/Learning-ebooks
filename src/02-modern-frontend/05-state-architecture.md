# State Architecture: Where Every Piece of State Should Live

## Where we are

Chapters 2–4 introduced several kinds of state: local component state, server state in a query cache, and form state. Real applications also have URL state, session state and shared client state. This chapter gives a method to classify every piece of state and decide where it belongs, which prevents the most common large-app problems: duplicated data, stale copies and impossible combinations.

Ideas this chapter uses:

- **Derived value**: a value computed from other state during render rather than stored (Chapter 2).
- **Query string**: the `?key=value` part of a URL, which can be shared and bookmarked (Book 00, Chapter 7).
- **Finite state machine**: a model with a fixed set of states and allowed transitions between them; it makes invalid combinations impossible.

## The problem

"Which state management library should I use?" is the wrong first question. The right question is: **what kinds of state do I have, and where should each kind live?** Once you classify state, the tool choice becomes obvious, and most apps need far less global state than people think.

## First principle: classify your state

| Kind | Examples | Best home |
|---|---|---|
| **Server/remote state** | Products, orders, user profile, messages | Server-state cache (TanStack Query, SWR) or Server Components / loaders |
| **URL state** | Search query, filters, sort, page, selected tab, open item ID | The URL (path + query params) |
| **Form state** | Input values, validation errors, dirty/touched | Form library or the form itself (uncontrolled + actions) |
| **Local UI state** | Is this dropdown open? Hover? Which accordion item? | `useState` in the component |
| **Shared UI/client state** | Cart (before checkout), sidebar collapsed, theme, toasts, multi-step wizard data | Lifted state → Context (if rarely changing) → small store (Zustand/Jotai/Redux) |
| **Persisted client state** | Preferences, drafts, offline queue | localStorage / IndexedDB, wrapped by a store |
| **Session/auth state** | Who is logged in | HttpOnly cookie on the server; a small client copy (user name/avatar) from the server |

!!! tip "The decision ladder"
    For each piece of state, stop at the first rung that works:
    1. Can it be **derived** from other state? → derive it, do not store it.
    2. Is it **from the server**? → server-state cache / Server Components.
    3. Should it survive reload or be **shareable by link**? → URL.
    4. Is it used by **one component**? → `useState`.
    5. Used by **a few nearby components**? → lift to the common parent.
    6. Used **widely but changes rarely**? → Context.
    7. Used **widely and changes often**? → a store library with selectors.

## URL state in practice

```tsx
// With React Router (useSearchParams), similar in Next.js (useSearchParams + router.push)
function ProductFilters() {
  const [params, setParams] = useSearchParams();
  const sort = params.get("sort") ?? "popular";
  const category = params.get("category") ?? "all";

  function update(key: string, value: string) {
    setParams(prev => {
      const next = new URLSearchParams(prev);
      value ? next.set(key, value) : next.delete(key);
      next.delete("page");                 // reset pagination when filters change
      return next;
    }, { replace: true });                 // do not flood history on every change
  }
  // render selects bound to sort/category calling update(...)
}
```

Libraries like **nuqs** give type-safe, `useState`-like hooks for URL query params. Benefits: shareable links, Back button works, state survives reload, analytics see real states.

## Client stores: when and which

When you truly need shared, frequently changing client state (a complex editor, a canvas tool, a music player, a large multi-step flow), use a store.

### Zustand (simple, popular)

```tsx
import { create } from "zustand";
import { persist } from "zustand/middleware";

type CartItem = { id: string; name: string; price: number; qty: number };
type CartStore = {
  items: CartItem[];
  add: (item: Omit<CartItem, "qty">) => void;
  remove: (id: string) => void;
  clear: () => void;
};

export const useCart = create<CartStore>()(persist((set) => ({
  items: [],
  add: (item) => set((s) => {
    const found = s.items.find(i => i.id === item.id);
    return { items: found
      ? s.items.map(i => i.id === item.id ? { ...i, qty: i.qty + 1 } : i)
      : [...s.items, { ...item, qty: 1 }] };
  }),
  remove: (id) => set((s) => ({ items: s.items.filter(i => i.id !== id) })),
  clear: () => set({ items: [] }),
}), { name: "cart" }));

// Components subscribe to SLICES: re-render only when that slice changes
function CartBadge() {
  const count = useCart((s) => s.items.reduce((n, i) => n + i.qty, 0));
  return <span aria-label={`${count} items in cart`}>{count}</span>;
}
```

### Other options

| Library | Model | Notes |
|---|---|---|
| **Redux Toolkit** | One global store, reducers, actions, devtools time-travel | Great for large teams wanting strict patterns; RTK Query for server state |
| **Zustand** | Small hook-based stores with selectors | Minimal boilerplate; most popular choice for new apps |
| **Jotai** | Atoms (small independent pieces of state) composed together | Fine-grained updates; good for editors |
| **XState / Store** | State machines and statecharts | Complex flows with many states (checkout, onboarding, media players) |
| **MobX / signals libraries** | Observable/reactive values | Automatic dependency tracking |

!!! challenge "Checkpoint: classify real state"
    List every piece of state in an app you know (for example a product listing page with filters, cart, login and a modal). For each, write its class (server, URL, form, local UI, shared client, persisted, session) and its home. You are ready to continue if no piece of data has two homes and every filter that should be shareable lives in the URL.

## State machines: making complex flows correct

Many UI bugs are **impossible states** that became possible: a "Submit" button clickable while already submitting, an error shown together with success, a video "playing" while "loading". A **finite state machine** lists every state and the allowed transitions.

```text
        submit            success
 idle ─────────► submitting ─────────► success
   ▲                 │
   │     retry       │ failure
   └──────────── error ◄┘
```

You can implement this with a `useReducer` that ignores invalid transitions, or with XState for complex flows:

```tsx
type S = { status: "idle" } | { status: "submitting" } | { status: "success"; id: string } | { status: "error"; msg: string };
type E = { type: "SUBMIT" } | { type: "OK"; id: string } | { type: "FAIL"; msg: string } | { type: "RETRY" };

function reducer(s: S, e: E): S {
  switch (s.status) {
    case "idle":       return e.type === "SUBMIT" ? { status: "submitting" } : s;
    case "submitting": return e.type === "OK" ? { status: "success", id: e.id }
                            : e.type === "FAIL" ? { status: "error", msg: e.msg } : s;
    case "error":      return e.type === "RETRY" ? { status: "submitting" } : s;
    case "success":    return s;
  }
}
```

A second SUBMIT while submitting simply does nothing — the bug is structurally impossible.

## Component architecture patterns

### Container vs presentational (smart vs dumb) components

- **Presentational** components receive data via props and render it. No fetching, no global state. Easy to test, reuse and show in Storybook.
- **Container** components fetch data, connect to stores, and pass data down.

Hooks blurred this line, but the idea still helps: keep most components "dumb" and push data access to the edges (route components, Server Components, custom hooks).

### Composition over configuration

Prefer components that accept `children` and sub-components over one giant component with 30 boolean props.

```tsx
// Configuration explosion
<Modal title="Delete?" showFooter showCancel cancelText="No" confirmText="Yes" danger onConfirm={...} />

// Composition (compound components)
<Dialog>
  <Dialog.Title>Delete this project?</Dialog.Title>
  <Dialog.Description>This cannot be undone.</Dialog.Description>
  <Dialog.Footer>
    <Dialog.Close>Cancel</Dialog.Close>
    <Button variant="danger" onClick={onDelete}>Delete</Button>
  </Dialog.Footer>
</Dialog>
```

### Headless components

**Headless** UI libraries (Radix UI, React Aria, Headless UI, Ark UI, Base UI) provide behavior and accessibility (focus management, keyboard navigation, ARIA) **without styles**. You add your own styling. This is the dominant way to build design systems in 2026 (shadcn/ui popularized copying Radix-based, Tailwind-styled components into your codebase).

### Feature-based folder structure

Organize by **feature**, not by file type, once the app grows:

```text
src/
├── app/                 # routes / pages (framework)
├── features/
│   ├── cart/
│   │   ├── components/  # CartDrawer.tsx, CartItem.tsx
│   │   ├── hooks/       # useCart.ts
│   │   ├── api.ts       # cart API calls + schemas
│   │   └── index.ts     # public exports of the feature
│   ├── checkout/
│   └── products/
├── components/ui/       # shared design-system components (Button, Dialog, Input)
├── lib/                 # generic utilities (fetch client, formatters)
└── styles/
```

Rule: features may import from `components/ui` and `lib`, but **not from other features' internals** (only from their `index.ts`). This keeps features independent and deletable — a core idea in frontend system design (Book 03) and best practices (Book 12).

## What comes next

So far React has run in the browser. Rendering only in the browser makes the first load slow and hurts SEO, and keeping data fetching on the client causes waterfalls. Chapter 6 introduces Next.js, server rendering and React Server Components, which move work to the server.

!!! summary "Chapter summary"
    - Classify state: server, URL, form, local UI, shared client, persisted, session.
    - Climb the decision ladder: derive → server cache → URL → local → lifted → context → store.
    - Put filters, search, sort and pagination in the URL.
    - Use a small store (Zustand) with selectors for frequently changing shared client state.
    - State machines eliminate impossible states in complex flows.
    - Prefer composition, headless components and feature-based folders.

!!! exercise "Exercises"
    1. List every piece of state in an app you use (e.g., an email client) and classify it with the table.
    2. Move a product page's filters and sort into the URL; confirm Back/Forward and reload work.
    3. Implement a cart with Zustand + persist and a badge that only re-renders when the count changes.
    4. Model a file upload flow (idle → selecting → uploading(progress) → success | error → retry) as a reducer state machine.

!!! quiz "Quiz"
    1. A checkout flow has `isLoading`, `isError`, `isSuccess` and `isEditing` booleans. How many combinations exist, how many are valid, and how does a state machine fix this?
    2. Search text, sort order and page number are kept in component state. Name two user-visible problems and the fix.
    3. A Zustand store holds `cartItems` and also `cartTotal`. What risk does storing `cartTotal` create?
    4. The current user's profile is copied from the query cache into a global store at login. What bug appears when the user edits their name in settings?
    5. When is React context the wrong tool for shared state that changes many times per second?
