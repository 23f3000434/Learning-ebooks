# Why Frameworks Exist, and React's Mental Model

## Where we are

Book 01 ended with a weather dashboard built without a framework. Its hardest parts were keeping the DOM in sync with changing state and re-rendering correctly after every change (Book 01, Chapters 7 and 11). React solves exactly that: you describe what the UI should look like for a given state, and React works out the DOM changes. This chapter builds the mental model every later chapter uses.

How this book is built:

- Chapters 1–2: React's model (components, rendering, state, hooks).
- Chapters 3–5: data and state at application scale (server data, forms, where state lives).
- Chapter 6: Next.js and rendering on the server.
- Chapters 7–8: styling, design systems and accessibility.
- Chapters 9–10: testing and performance.
- Chapter 11: the wider framework landscape and how to choose.

Ideas this chapter uses:

- **State → render**: keep data in one place and rebuild the view from it (Book 01, Chapter 7).
- **Pure function**: a function whose result depends only on its inputs and which changes nothing outside itself (Book 01, Chapter 4).
- **Reference equality**: two objects are "equal" with `===` only if they are the same object (Book 01, Chapter 4). React uses this to decide what changed.

## The problem frameworks solve

At the end of Book 01 we built an app by hand and felt three pains:

1. **Keeping the DOM in sync with state.** Every time data changes, we must find and update the right DOM nodes. Miss one, and the screen lies.
2. **Re-rendering everything is simple but slow and destructive** (loses focus, scroll, input text).
3. **Code organization.** HTML strings, global event handlers, and state are scattered.

A UI framework solves these with one big idea.

## First principle: UI = f(state)

**The UI is a function of the state.** You describe *what the screen should look like for a given state*, and the framework figures out *how to change the DOM* to get there.

```text
        state  ──►  your component functions  ──►  description of UI
                                                        │
                       framework compares old vs new description (diff)
                                                        │
                                       minimal DOM updates  ──►  screen
```

This is called **declarative** UI (you declare the result). The opposite, **imperative** UI, is writing every step ("create li, set text, append, remove class..."). Declarative code is shorter, more predictable, and easier to test.

## Why React

React (by Meta, 2013) popularized this model. In 2026 it is still the most widely used UI library, with the largest ecosystem (Next.js, React Native, thousands of libraries) and the most jobs. The ideas transfer to every other framework. This book uses **React 19**.

## Components

A **component** is a JavaScript function that returns a description of UI. Component names start with a capital letter.

```tsx
function Greeting() {
  return <h1>Hello, world</h1>;
}
```

That HTML-like syntax is **JSX**. It is not HTML; a compiler turns it into function calls:

```tsx
<h1 className="title">Hello</h1>
// becomes roughly:
jsx("h1", { className: "title", children: "Hello" })
// which returns a plain object:
{ type: "h1", props: { className: "title", children: "Hello" } }
```

These plain objects are **React elements**: lightweight descriptions, not real DOM nodes. Creating them is cheap.

### JSX rules

```tsx
function ProductCard() {
  const name = "Red Runner";
  const price = 4999;
  const inStock = true;
  return (
    <article className="card">                       {/* className, not class */}
      <h3>{name}</h3>                                 {/* {} embeds any JS expression */}
      <p>₹{price.toLocaleString("en-IN")}</p>
      {inStock ? <span>In stock</span> : <span>Sold out</span>}
      {inStock && <button type="button">Add</button>}
      <label htmlFor="qty">Qty</label>               {/* htmlFor, not for */}
      <input id="qty" style={{ width: 60 }} />        {/* style takes an object */}
    </article>
  );
}
```

- Return **one root element** (or a Fragment `<>...</>`).
- Close every tag (`<input />`, `<img />`).
- `{}` holds expressions, not statements (no `if` inside JSX; use ternary or `&&`).
- Attributes are camelCase: `onClick`, `tabIndex`, `aria-*` and `data-*` stay dashed.

!!! warning "The && trap with numbers"
    `{count && <Badge />}` renders the number **0** on screen when count is 0, because `0` is falsy but React renders numbers. Write `{count > 0 && <Badge />}`.

## Props: inputs to components

**Props** (properties) are the arguments passed to a component. They flow **one way**: parent → child. A component must **never modify its props**.

```tsx
type ProductCardProps = {
  name: string;
  price: number;
  onAdd: (name: string) => void;
  badge?: string;
};

function ProductCard({ name, price, onAdd, badge }: ProductCardProps) {
  return (
    <article className="card">
      {badge && <span className="badge">{badge}</span>}
      <h3>{name}</h3>
      <p>₹{price}</p>
      <button type="button" onClick={() => onAdd(name)}>Add to cart</button>
    </article>
  );
}

function Shop() {
  return (
    <ProductCard name="Red Runner" price={4999} badge="New"
                 onAdd={(n) => console.log("added", n)} />
  );
}
```

Data goes down via props; events go up via **callback props** (`onAdd`). This "data down, events up" pattern is the backbone of React apps.

### children

Whatever you put between a component's tags arrives as `props.children`. This enables **composition**:

```tsx
function Card({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="card">
      <h2>{title}</h2>
      {children}
    </section>
  );
}

<Card title="Shipping">
  <p>Free delivery over ₹999.</p>
</Card>
```

## Rendering lists and keys

```tsx
function ProductList({ products }: { products: Product[] }) {
  if (products.length === 0) return <p>No products found.</p>;
  return (
    <ul>
      {products.map((p) => (
        <li key={p.id}>
          <ProductCard name={p.name} price={p.price} onAdd={addToCart} />
        </li>
      ))}
    </ul>
  );
}
```

A **key** tells React which item is which between renders. With stable keys, React can move, insert and delete items correctly and keep each item's state (like input text) attached to the right item.

!!! warning "Do not use array index as key for lists that change"
    If you delete the first item and keys are indexes, every remaining item gets a different key → React reuses the wrong DOM and state for the wrong items (e.g., a checked checkbox jumps to the wrong row). Use a stable ID from your data. Index keys are only OK for static lists that never reorder.

!!! challenge "Checkpoint: components and lists"
    Build a `ProductList` component that receives an array of products as a prop and renders a `ProductCard` for each, with a stable `key`. Add a button in the parent that reverses the array. You are ready to continue if each card keeps its own internal state (for example, a "show details" toggle) after reversing, and you can explain why using the array index as the key would break that.

## Rendering: what actually happens

Understanding this precisely will make you better than most React developers.

1. **Trigger.** A render is triggered by: the initial mount, or a **state update** in a component (or its parent re-rendering, or a context it uses changing).
2. **Render phase.** React **calls your component function**. It returns new React elements. React calls child components too, recursively.
3. **Reconciliation (diffing).** React compares the new element tree with the previous one.
4. **Commit phase.** React applies the minimal set of changes to the real DOM. Then it runs effects.
5. The browser paints.

```text
setState ──► render (call components) ──► diff old vs new ──► commit DOM changes ──► effects ──► paint
```

### The diffing rules (reconciliation)

Comparing two trees perfectly is very expensive (O(n³)). React uses two simple rules to make it O(n):

1. **Different element type at the same position → throw away the old subtree and build a new one.** (`<div>` became `<section>`, or `<ProductCard>` became `<ProductRow>`: all state below is lost.)
2. **Same type at the same position → keep the DOM node / component instance and update changed props.** For lists, **keys** decide "same position".

!!! simple "In simple words"
    React re-runs your functions, gets a new picture, compares it with the old picture, and only touches the DOM where the pictures differ. Your job is to keep component functions **pure** and **fast**; React's job is to update the DOM efficiently.

### Re-rendering is normal

When a component's state changes, React re-renders **that component and all its children** by default. Beginners panic about this. Do not: rendering is calling functions and comparing objects — usually very fast. It only becomes a problem with very large trees or expensive computations, which we handle in the performance chapter. And the **React Compiler** (stable since late 2025) now automatically memoizes most components and values, eliminating most unnecessary re-renders without manual work.

## Components must be pure

During rendering, a component must:

- Return the same output for the same props, state and context.
- **Not** change anything outside itself: no modifying variables outside, no DOM manipulation, no network calls, no `Math.random()` that affects output, no `Date.now()` used for rendering decisions without care.

Side effects belong in **event handlers** (mostly) or **effects** (sometimes). React's **Strict Mode** in development calls your components twice to help catch impure code.

```tsx
let renderCount = 0;
function Bad() {
  renderCount++;                  // WRONG: mutating outside variable during render
  return <p>{renderCount}</p>;
}
```

## Where React runs

- **Client-side**: React in the browser creates and updates DOM (React DOM).
- **Server-side**: React on the server renders components to HTML (SSR) or to a special stream for **Server Components** (later chapter).
- **Native**: React Native renders to iOS/Android native views.

The component model is the same everywhere; only the **renderer** changes.

## Starting a React app in 2026

| Option | When |
|---|---|
| **Next.js** (`npx create-next-app@latest`) | Full-stack apps, SEO, server rendering, most production websites |
| **React Router v7 (framework mode)** / **TanStack Start** | Full-stack alternative to Next.js with different trade-offs |
| **Vite + React** (`npm create vite@latest -- --template react-ts`) | Single-page apps (SPAs), dashboards behind login, learning |
| **Expo** | Mobile apps with React Native |

For learning the core of React, Vite is simplest. We will use Next.js later in the book.

```bash
npm create vite@latest react-shop -- --template react-ts
cd react-shop && npm install && npm run dev
```

```tsx
// src/main.tsx
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>
);
```

## What comes next

Your components can now display data passed in as props. But a UI must also remember things and change: what the user typed, which tab is open, whether a request is loading. Chapter 2 introduces state and hooks, React's way of giving components memory.

!!! summary "Chapter summary"
    - UI = f(state): describe the result; React computes the DOM changes.
    - Components are functions returning JSX; JSX compiles to plain element objects.
    - Props flow down (read-only); events flow up through callbacks; `children` enables composition.
    - Lists need stable keys from data.
    - Render → reconcile (diff) → commit → effects → paint. Different type = rebuild; same type = update.
    - Components must be pure during render.

!!! exercise "Exercises"
    1. Build a `ProductCard` and `ProductList` from an array of 6 products, with an empty state.
    2. Make a list with index keys and text inputs inside each item; delete the first item and observe the bug. Fix it with real IDs.
    3. Build a `Card` component that uses `children`, and a `Layout` component with `header`, `sidebar` and `children` props.
    4. Explain in your own words what React does between `setState` and pixels on the screen.

!!! quiz "Quiz"
    1. A list of editable rows uses `key={index}`. The user types in row 2's input, then deletes row 1. What does the user see in the input of the row that is now first? Why?
    2. A component renders `<Counter />` in one branch and `<div><Counter /></div>` in the other. What happens to `Counter`'s state when the branch switches?
    3. Why must a component not call `fetch` or change a global variable directly in its body? What can go wrong with React's Strict Mode or concurrent rendering?
    4. A parent re-renders. Which children re-render by default, and does that mean the DOM is rewritten?
    5. Explain the difference between a React element (the object JSX produces) and a component.
