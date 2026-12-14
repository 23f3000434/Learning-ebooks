# State, Events and Hooks

## Where we are

Chapter 1 established that the UI is a function of state, and that components render from props. This chapter gives components their own memory with `useState`, explains why each render sees a snapshot of state, and introduces the other hooks: reducers for complex updates, refs for values that should not re-render, effects for synchronising with systems outside React, and context for values many components need.

Ideas this chapter uses:

- **Closure**: a function remembers the variables in scope when it was created (Book 01, Chapter 5). Each render's event handlers close over that render's state.
- **Re-render**: React calling your component function again to get new output (Chapter 1).
- **External system**: anything React does not control, such as a WebSocket, a timer, the browser's `document.title` or a third-party widget.

## First principle: state is memory that triggers re-renders

A normal variable inside a component is recreated on every render, and changing it does not update the screen. React needs two things: **remember a value between renders**, and **re-render when it changes**. That is what **state** is.

```tsx
import { useState } from "react";

function Counter() {
  const [count, setCount] = useState(0);   // [current value, setter], initial 0
  return (
    <button type="button" onClick={() => setCount(count + 1)}>
      Clicked {count} times
    </button>
  );
}
```

What happens on click: `setCount(1)` → React schedules a re-render → calls `Counter()` again → `useState` now returns `1` → new JSX → DOM text updated.

## Hooks

Functions starting with `use` are **hooks**. They let function components use React features (state, effects, context, refs...).

### Rules of hooks

1. **Call hooks only at the top level** of a component or custom hook — not inside conditions, loops, or nested functions.
2. **Call hooks only from React functions** (components or custom hooks).

Why? React stores hook data in an ordered list per component instance. It identifies each hook **by call order**. If a hook is sometimes skipped, the order shifts and every hook after it gets the wrong data. (The new `use()` API is the one exception that may be called conditionally.)

## State updates in depth

### State is a snapshot

Inside one render, `count` is a **constant**. Setting state does not change the variable now; it requests a new render with a new value.

```tsx
function Counter() {
  const [count, setCount] = useState(0);
  function addThree() {
    setCount(count + 1);   // count is 0 → request 1
    setCount(count + 1);   // count is STILL 0 → request 1
    setCount(count + 1);   // → request 1
  }                         // result: 1, not 3
  // ...
}
```

### Updater functions

When the new state depends on the previous state, pass a function:

```tsx
setCount(c => c + 1);
setCount(c => c + 1);
setCount(c => c + 1);      // result: 3 — each updater receives the latest pending value
```

### Batching

React **batches** multiple state updates in the same event (and since React 18, in timeouts and promises too) into **one** re-render. Efficient by default.

### Never mutate state; replace it

React decides whether to re-render by comparing the old and new value with `Object.is` — for objects and arrays that means **comparing references**. If you mutate the same object, the reference is unchanged and React may skip the update.

```tsx
const [user, setUser] = useState({ name: "Asha", prefs: { theme: "light" } });

// WRONG: mutation — same object reference
user.prefs.theme = "dark";
setUser(user);

// RIGHT: new objects along the changed path
setUser(u => ({ ...u, prefs: { ...u.prefs, theme: "dark" } }));

// Arrays
setItems(items => [...items, newItem]);                       // add
setItems(items => items.filter(i => i.id !== id));            // remove
setItems(items => items.map(i => i.id === id ? { ...i, done: !i.done } : i));  // update one
```

### Lazy initial state

```tsx
const [todos, setTodos] = useState(() => JSON.parse(localStorage.getItem("todos") ?? "[]"));
// The function runs only on the first render, not every render.
```

## Handling events

```tsx
function SearchBox({ onSearch }: { onSearch: (q: string) => void }) {
  const [query, setQuery] = useState("");

  function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    onSearch(query.trim());
  }

  return (
    <form onSubmit={handleSubmit} role="search">
      <label htmlFor="q">Search</label>
      <input id="q" value={query} onChange={(e) => setQuery(e.target.value)} />
      <button type="submit">Go</button>
    </form>
  );
}
```

Pass a function (`onClick={handleClick}` or `onClick={() => doThing(id)}`), not a call (`onClick={handleClick()}` runs it during render — a classic bug).

## Where should state live? (lifting state up)

**Rule:** put state in the **closest common parent** of all components that need it.

If `FilterBar` sets a filter and `ProductList` reads it, neither can own it alone. Lift it to their parent:

```tsx
function ShopPage({ products }: { products: Product[] }) {
  const [filter, setFilter] = useState("");
  const visible = products.filter(p => p.name.toLowerCase().includes(filter.toLowerCase()));
  return (
    <>
      <FilterBar value={filter} onChange={setFilter} />
      <ProductList products={visible} />
    </>
  );
}
```

### Derive, do not duplicate

Notice `visible` is **computed during render**, not stored in state. If a value can be computed from existing props/state, **do not put it in state**. Duplicated state gets out of sync.

```tsx
// WRONG: duplicated state + effect to sync it
const [items, setItems] = useState<Item[]>([]);
const [total, setTotal] = useState(0);
useEffect(() => setTotal(items.reduce((s, i) => s + i.price, 0)), [items]);

// RIGHT: derive
const total = items.reduce((s, i) => s + i.price, 0);
```

### Controlled vs uncontrolled inputs

- **Controlled**: React state holds the value (`value={query} onChange=...`). You can validate and transform on every keystroke.
- **Uncontrolled**: the DOM holds the value; you read it when needed (via `FormData` on submit or a ref). Less code, fewer re-renders. Works great with form actions (next chapters).

## useReducer: state with rules

When state has many related fields or many kinds of updates, a **reducer** keeps logic in one place. A reducer is a pure function: `(state, action) => newState`.

```tsx
type CartItem = { id: string; name: string; price: number; qty: number };
type CartState = { items: CartItem[] };
type CartAction =
  | { type: "add"; item: Omit<CartItem, "qty"> }
  | { type: "remove"; id: string }
  | { type: "setQty"; id: string; qty: number }
  | { type: "clear" };

function cartReducer(state: CartState, action: CartAction): CartState {
  switch (action.type) {
    case "add": {
      const existing = state.items.find(i => i.id === action.item.id);
      if (existing) {
        return { items: state.items.map(i => i.id === action.item.id ? { ...i, qty: i.qty + 1 } : i) };
      }
      return { items: [...state.items, { ...action.item, qty: 1 }] };
    }
    case "remove":
      return { items: state.items.filter(i => i.id !== action.id) };
    case "setQty":
      return { items: state.items.map(i => i.id === action.id ? { ...i, qty: Math.max(1, action.qty) } : i) };
    case "clear":
      return { items: [] };
  }
}

function Cart() {
  const [state, dispatch] = useReducer(cartReducer, { items: [] });
  const total = state.items.reduce((s, i) => s + i.price * i.qty, 0);
  // dispatch({ type: "add", item: { id: "p1", name: "Pen", price: 20 } })
}
```

Benefits: all update logic in one testable pure function; events described by intent ("add", "remove"); impossible to forget a case with TypeScript.

## useRef: memory that does not re-render

`useRef` gives you a box `{ current: value }` that persists across renders. Changing `.current` does **not** trigger a re-render.

Two uses:

1. **Referencing DOM nodes:**

```tsx
function SearchInput() {
  const inputRef = useRef<HTMLInputElement>(null);
  return (
    <>
      <input ref={inputRef} />
      <button type="button" onClick={() => inputRef.current?.focus()}>Focus</button>
    </>
  );
}
```

In React 19, `ref` is a normal prop for function components (no more `forwardRef`).

2. **Storing mutable values that are not for display:** timer IDs, previous values, an AbortController, a WebSocket instance.

!!! warning "Do not read or write ref.current during render"
    Refs are an escape hatch for things outside React's rendering. Reading them during render makes output unpredictable. Use them in event handlers and effects.

!!! challenge "Checkpoint: state snapshot"
    Write a button handler that calls `setCount(count + 1)` three times, and another that calls `setCount(c => c + 1)` three times. Predict how much each click adds, then test. You are ready to continue if your predictions were correct and you can explain them with the "state is a snapshot" rule.

## useEffect: synchronizing with the outside world

An **effect** runs **after** React commits to the screen. Its purpose: **synchronize** your component with an **external system** — something not controlled by React: a browser API, a WebSocket, a third-party widget, a timer, document title, analytics.

```tsx
function ChatRoom({ roomId }: { roomId: string }) {
  useEffect(() => {
    const conn = createConnection(roomId);   // start syncing
    conn.connect();
    return () => conn.disconnect();          // cleanup: stop syncing
  }, [roomId]);                              // re-sync when roomId changes
  return <h1>Welcome to {roomId}</h1>;
}
```

### The dependency array

- `useEffect(fn)` — runs after **every** render.
- `useEffect(fn, [])` — runs after the **first** render only (and cleans up on unmount).
- `useEffect(fn, [a, b])` — runs after the first render and whenever `a` or `b` changed.

**Every reactive value used inside the effect (props, state, functions defined in the component) must be in the dependency array.** The `react-hooks/exhaustive-deps` lint rule enforces this. Do not silence it — restructure instead.

### Cleanup

The cleanup function runs before the effect runs again and when the component unmounts. In development, Strict Mode deliberately mounts, unmounts and re-mounts components once, to prove your cleanup works. If something breaks or runs twice visibly, your effect is missing cleanup.

### You might not need an effect

Most beginner effects are unnecessary and cause bugs. Effects are for **external systems**, not for:

| Instead of an effect to... | Do this |
|---|---|
| Compute a value from props/state | Calculate during render (`const total = ...`) |
| Respond to a user event (submit, click) | Put the logic in the **event handler** |
| Reset state when a prop changes | Give the component a `key` (`<Profile key={userId} />`) |
| Fetch data | Use a data library (TanStack Query) or framework loaders/Server Components |
| Notify a parent of a change | Call the parent's callback in the event handler |

```tsx
// WRONG: effect chain driven by an event
useEffect(() => {
  if (submitted) { postOrder(order); showToast("Ordered!"); }
}, [submitted]);

// RIGHT: do it where the event happens
async function handleSubmit() {
  await postOrder(order);
  showToast("Ordered!");
}
```

### Fetching in an effect (if you must) — handle races

```tsx
function Product({ id }: { id: string }) {
  const [product, setProduct] = useState<Product | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setProduct(null);
    setError(null);
    fetch(`/api/products/${id}`, { signal: controller.signal })
      .then(r => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })
      .then(setProduct)
      .catch(e => { if (e.name !== "AbortError") setError(e.message); });
    return () => controller.abort();          // ignore stale responses
  }, [id]);
  // render loading / error / product
}
```

That is a lot of code for one fetch, and it still lacks caching, deduplication, retries and background refresh. That is why we use TanStack Query or Server Components (next chapter).

### Stale closures

Every render creates new functions that **close over** that render's values (Book 01, closures). An effect or interval created in an old render sees old values:

```tsx
function Timer() {
  const [count, setCount] = useState(0);
  useEffect(() => {
    const id = setInterval(() => setCount(count + 1), 1000);   // count is always 0 here!
    return () => clearInterval(id);
  }, []);                                                       // stuck at 1
}
// Fix: updater function — no need to read count
// setInterval(() => setCount(c => c + 1), 1000);
```

React 19.2 adds `useEffectEvent` to read the latest props/state inside an effect without re-running it.

## useMemo and useCallback

- `useMemo(() => compute(a, b), [a, b])` — cache a **computed value** between renders until dependencies change.
- `useCallback(fn, [deps])` — cache a **function identity** between renders.

They exist for performance (skip expensive recalculation; keep stable references for memoized children or effect dependencies). With the **React Compiler** enabled, you rarely need to write them by hand. Without the compiler, use them only when you measure a problem.

## useContext: avoiding prop drilling

Passing props through many layers that do not use them ("prop drilling") is tedious. **Context** lets a parent provide a value to any descendant.

```tsx
type Theme = "light" | "dark";
const ThemeContext = createContext<{ theme: Theme; toggle: () => void } | null>(null);

function ThemeProvider({ children }: { children: React.ReactNode }) {
  const [theme, setTheme] = useState<Theme>("light");
  const value = useMemo(() => ({ theme, toggle: () => setTheme(t => t === "light" ? "dark" : "light") }), [theme]);
  return <ThemeContext value={value}>{children}</ThemeContext>;   // React 19: <Context> as provider
}

function useTheme() {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error("useTheme must be used inside ThemeProvider");
  return ctx;
}

function ThemeButton() {
  const { theme, toggle } = useTheme();
  return <button type="button" onClick={toggle}>Theme: {theme}</button>;
}
```

!!! warning "Context is not a state manager"
    When a context value changes, **every** component that uses it re-renders. Context is great for values that change rarely: theme, current user, locale, feature flags, dependency injection. For frequently changing global state, use a store library (Zustand etc.) with selective subscriptions.

## Custom hooks: reusing logic

A **custom hook** is a function starting with `use` that calls other hooks. It shares **logic**, not state — each component calling it gets its own state.

```tsx
function useDebouncedValue<T>(value: T, delay = 300): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setDebounced(value), delay);
    return () => clearTimeout(t);
  }, [value, delay]);
  return debounced;
}

function useLocalStorage<T>(key: string, initial: T) {
  const [value, setValue] = useState<T>(() => {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : initial;
  });
  useEffect(() => { localStorage.setItem(key, JSON.stringify(value)); }, [key, value]);
  return [value, setValue] as const;
}

function useOnlineStatus() {
  return useSyncExternalStore(
    (cb) => { addEventListener("online", cb); addEventListener("offline", cb);
              return () => { removeEventListener("online", cb); removeEventListener("offline", cb); }; },
    () => navigator.onLine,
    () => true,                     // server snapshot
  );
}
```

`useSyncExternalStore` is the correct hook for subscribing to external stores (browser APIs, store libraries).

## Other React 19 hooks and APIs

| API | Purpose |
|---|---|
| `useId()` | Stable unique IDs for accessibility attributes (`htmlFor`/`id`), safe with SSR |
| `useTransition()` | Mark an update as non-urgent so typing stays responsive while a heavy update renders |
| `useDeferredValue(v)` | Show the old value while the new expensive one renders in the background |
| `use(promise / context)` | Read a promise (with Suspense) or context; may be called conditionally |
| `useActionState` | State for form actions (pending, result, errors) |
| `useFormStatus` | Read the pending state of the parent form |
| `useOptimistic` | Show an optimistic result while an async action is in flight |
| `<Activity>` (19.2) | Hide part of the UI while keeping its state, and pre-render hidden UI |

We use the form-related ones in the forms chapter.

## What comes next

State and hooks handle data that lives in the browser. Most real data, however, lives on a server: it can be changed by other users, can go stale and must be fetched, cached and refreshed. Chapter 3 explains why server state needs different tools.

!!! summary "Chapter summary"
    - State = remembered value that triggers re-render. It is a snapshot per render.
    - Use updater functions when the next state depends on the previous one. Never mutate.
    - Put state in the closest common parent; derive everything you can.
    - `useReducer` for complex update logic; `useRef` for DOM nodes and non-visual mutable values.
    - Effects synchronize with external systems; most effects are unnecessary. Always clean up.
    - Context for rarely changing global values. Custom hooks share logic.

!!! exercise "Exercises"
    1. Build a shopping cart with `useReducer` (add, remove, change quantity, clear) and show the total (derived).
    2. Write a `useFetch(url)` hook with loading/error/data and abort on change — then list 3 things it still lacks compared to TanStack Query.
    3. Build a theme provider with context and persist the theme with `useLocalStorage`.
    4. Find and fix a stale closure: an interval that logs a counter value.

!!! quiz "Quiz"
    1. `useEffect(() => { const id = setInterval(() => setSeconds(seconds + 1), 1000); return () => clearInterval(id); }, []);` The display stops at 1. Why, and give a fix.
    2. `const options = { region: "in" }; useEffect(() => { connect(options); }, [options]);` reconnects on every render. Why, and how do you fix it?
    3. A component stores `fullName` in state and updates it in an effect whenever `firstName` or `lastName` change. What is wrong, and what should it do?
    4. When should you use `useRef` instead of `useState`? Give two examples.
    5. A theme value is provided through context at the app root. Changing the theme makes 2,000 components re-render. What determines which components re-render, and how can you limit it?
