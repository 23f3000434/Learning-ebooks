# The DOM and Events: Making Pages Interactive

## Where we are

Chapter 6 showed how to fetch data without freezing the page. This chapter shows how to display that data and respond to the user: JavaScript reads and changes the DOM tree that the browser built from your HTML (Chapter 1), and listens for events. The "state → render" pattern at the end of this chapter is the idea that React (Book 02) automates.

Ideas this chapter uses:

- **DOM**: the tree of objects the browser builds from HTML; changing it changes the page (Chapter 1, and Book 00, Chapter 7).
- **Layout**: the browser's calculation of every element's size and position (Chapter 3); some DOM reads force it to happen immediately.
- **XSS (cross-site scripting)**: an attack where text supplied by a user is inserted into the page as HTML and runs as script in other users' browsers.

## First principle: the DOM is a live tree of objects

When the browser parses HTML, it builds the **DOM** (Document Object Model): a tree of JavaScript objects, one for each element, text and comment. JavaScript can read and change this tree, and the browser updates the screen to match.

```html
<body>
  <h1>Cart</h1>
  <ul id="items"><li>Pen</li></ul>
</body>
```

```text
document
 └── html
      ├── head
      └── body
           ├── h1 ── "Cart"
           └── ul#items
                └── li ── "Pen"
```

Every framework (React, Vue, Svelte, Angular) ultimately creates and updates these same DOM nodes. Knowing the DOM makes frameworks understandable instead of magical.

## Selecting elements

```javascript
const title = document.querySelector("h1");               // first match (CSS selector)
const items = document.querySelectorAll("#items li");     // all matches (static NodeList)
const list  = document.getElementById("items");

const firstBtn = list.querySelector("button");            // search inside an element
title.closest("section");                                 // nearest ancestor matching
```

## Reading and changing elements

```javascript
title.textContent = "Your Cart";        // set text (safe: never parsed as HTML)
title.innerHTML = "<em>Cart</em>";      // parse as HTML — DANGEROUS with user input (XSS)

el.classList.add("active");
el.classList.remove("hidden");
el.classList.toggle("open");
el.classList.contains("open");

el.setAttribute("aria-expanded", "true");
el.getAttribute("href");
el.dataset.productId;                   // reads data-product-id="42"
el.hidden = true;                       // hide (HTML hidden attribute)
el.style.setProperty("--progress", "40%");   // prefer classes/CSS variables over inline styles

input.value;                            // current value of an input
checkbox.checked;
```

!!! danger "Never put user input into innerHTML"
    If a user's comment is `<img src=x onerror="stealCookies()">` and you do `div.innerHTML = comment`, that script runs in every visitor's browser. This is **XSS** (Cross-Site Scripting), one of the most common web vulnerabilities (Book 09). Use `textContent`, or create elements properly. Frameworks like React escape text by default.

## Creating and removing elements

```javascript
const li = document.createElement("li");
li.textContent = "Notebook";
li.dataset.id = "17";
list.append(li);                  // add at end (also: prepend, before, after)

li.remove();                      // remove
list.replaceChildren();           // remove all children

// Many items: build in a DocumentFragment, insert once (fewer layout recalculations)
const frag = document.createDocumentFragment();
for (const p of products) {
  const item = document.createElement("li");
  item.textContent = `${p.name} — ₹${p.price}`;
  frag.append(item);
}
list.append(frag);
```

### Templates

```html
<template id="product-card">
  <article class="card">
    <h3 class="card-title"></h3>
    <p class="card-price"></p>
    <button type="button" class="add">Add to cart</button>
  </article>
</template>
```

```javascript
const tpl = document.getElementById("product-card");
function renderCard(product) {
  const node = tpl.content.cloneNode(true);
  node.querySelector(".card-title").textContent = product.name;
  node.querySelector(".card-price").textContent = `₹${product.price}`;
  node.querySelector(".add").dataset.id = product.id;
  return node;
}
```

!!! challenge "Checkpoint: a list without a framework"
    Build a to-do list: an input, an Add button and a list. Clicking an item toggles "done"; a × button removes it. Use one event listener on the `<ul>` (event delegation), not one per item, and use `textContent` (never `innerHTML`) for the item text. You are ready to continue if typing `<img src=x onerror=alert(1)>` as an item shows that text literally instead of running it.

## Events

An **event** is a signal that something happened: a click, a key press, a form submit, the page loading, the network going offline.

```javascript
button.addEventListener("click", (event) => {
  console.log("clicked", event.target);
});
```

Common events:

| Category | Events |
|---|---|
| Mouse/pointer | `click`, `dblclick`, `pointerdown`, `pointerup`, `pointermove`, `pointerenter`, `pointerleave` |
| Keyboard | `keydown`, `keyup` (use `event.key`, e.g. `"Enter"`, `"Escape"`) |
| Form | `submit`, `input` (every change), `change` (committed change), `focus`, `blur`, `invalid` |
| Document/window | `DOMContentLoaded`, `load`, `resize`, `scroll`, `visibilitychange`, `online`, `offline`, `popstate` |

Use **pointer events** instead of separate mouse and touch events; they handle mouse, touch and pen in one API.

### The event object

```javascript
form.addEventListener("submit", (event) => {
  event.preventDefault();          // stop the browser's default action (page reload)
  const data = new FormData(form); // all named fields
  const email = data.get("email");
  // ...send with fetch
});

link.addEventListener("click", (e) => {
  e.target;         // the element actually clicked (may be a child)
  e.currentTarget;  // the element the listener is attached to
});
```

### Event propagation: capture, target, bubble

When you click a button inside a list inside a page, the event travels:

```text
1. CAPTURE phase:  window → document → html → body → ul → li → button
2. TARGET phase:   at the button
3. BUBBLE phase:   button → li → ul → body → html → document → window
```

By default, listeners run during the **bubble** phase. So a click on the button also triggers click listeners on the `li`, the `ul`, and the `body`.

```javascript
e.stopPropagation();   // stop going further up (use rarely; it breaks other code's listeners)
```

### Event delegation (very important pattern)

Instead of adding a listener to each of 1,000 buttons, add **one** listener to their common parent and check what was clicked. It uses less memory and automatically works for items added later.

```javascript
list.addEventListener("click", (e) => {
  const button = e.target.closest("button.add");
  if (!button || !list.contains(button)) return;
  addToCart(button.dataset.id);
});
```

### Removing listeners and avoiding leaks

```javascript
const controller = new AbortController();
window.addEventListener("resize", onResize, { signal: controller.signal });
window.addEventListener("scroll", onScroll, { signal: controller.signal, passive: true });
// later, remove all at once:
controller.abort();
```

`passive: true` on scroll/touch listeners tells the browser you will not call `preventDefault()`, so it can scroll immediately without waiting for your code — smoother scrolling.

### Keyboard accessibility in custom widgets

If you build a custom component (tabs, menu, combobox), follow the **WAI-ARIA Authoring Practices** keyboard patterns: Arrow keys move between items, Enter/Space activate, Esc closes, Tab moves out. Manage focus with `element.focus()` and make sure focus is always visible.

## Script loading: blocking, defer, async, module

```html
<script src="a.js"></script>             <!-- blocks HTML parsing while downloading and running -->
<script src="b.js" defer></script>       <!-- downloads in parallel, runs after HTML is parsed, in order -->
<script src="c.js" async></script>       <!-- downloads in parallel, runs as soon as ready, any order -->
<script type="module" src="d.js"></script>  <!-- deferred by default -->
```

Use `defer` (or `type="module"`) for your app scripts. Use `async` for independent third-party scripts like analytics.

## Measuring the DOM and avoiding layout thrashing

Reading layout properties (`offsetHeight`, `getBoundingClientRect()`, `scrollTop`) forces the browser to calculate layout **right now** if anything changed. Alternating writes and reads in a loop forces layout again and again — **layout thrashing**:

```javascript
// BAD: read-write-read-write... forces layout every iteration
for (const box of boxes) {
  box.style.width = box.parentElement.offsetWidth / 2 + "px";
}

// GOOD: read everything first, then write everything
const widths = boxes.map(b => b.parentElement.offsetWidth);
boxes.forEach((b, i) => { b.style.width = widths[i] / 2 + "px"; });
```

For animations driven by JS, use `requestAnimationFrame(callback)`, which runs your code right before the next paint.

## Observers: efficient watching

Instead of listening to `scroll` and checking positions manually (slow), use observers:

```javascript
// Lazy load or infinite scroll: know when an element enters the viewport
const io = new IntersectionObserver((entries) => {
  for (const entry of entries) {
    if (entry.isIntersecting) {
      loadMore();
    }
  }
}, { rootMargin: "200px" });     // start 200px before it is visible
io.observe(document.querySelector("#sentinel"));

// React to an element's size changes
const ro = new ResizeObserver(([entry]) => {
  console.log("new width", entry.contentRect.width);
});
ro.observe(chartContainer);

// Watch DOM changes (used by tools, extensions, testing)
const mo = new MutationObserver((mutations) => { /* ... */ });
mo.observe(document.body, { childList: true, subtree: true });
```

## Building a small app without a framework

To truly understand what frameworks do for you, build one small app in plain JS. A to-do list with the pattern **state → render**:

```javascript
// The single source of truth
let state = { todos: [], filter: "all" };

function setState(update) {
  state = { ...state, ...update };
  render();                                    // re-render whenever state changes
}

function render() {
  const list = document.querySelector("#todo-list");
  const visible = state.todos.filter(t =>
    state.filter === "all" ? true : state.filter === "done" ? t.done : !t.done);

  list.replaceChildren(...visible.map(todo => {
    const li = document.createElement("li");
    li.dataset.id = todo.id;
    li.innerHTML = `
      <label><input type="checkbox" ${todo.done ? "checked" : ""}> <span></span></label>
      <button type="button" class="delete" aria-label="Delete">×</button>`;
    li.querySelector("span").textContent = todo.text;   // user text via textContent: safe
    return li;
  }));
  document.querySelector("#count").textContent =
    `${state.todos.filter(t => !t.done).length} left`;
}

document.querySelector("#todo-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const input = e.currentTarget.elements.text;
  const text = input.value.trim();
  if (!text) return;
  setState({ todos: [...state.todos, { id: crypto.randomUUID(), text, done: false }] });
  input.value = "";
});

document.querySelector("#todo-list").addEventListener("click", (e) => {
  const li = e.target.closest("li");
  if (!li) return;
  const id = li.dataset.id;
  if (e.target.matches("input[type=checkbox]")) {
    setState({ todos: state.todos.map(t => t.id === id ? { ...t, done: !t.done } : t) });
  } else if (e.target.matches(".delete")) {
    setState({ todos: state.todos.filter(t => t.id !== id) });
  }
});

render();
```

Notice: we re-create the whole list on each change. This is simple and correct, but for big lists it is slow and it loses focus and scroll position inside the list. **Frameworks exist to solve exactly this**: you describe UI from state, and they update **only what changed** in the DOM efficiently. That is what React's reconciliation does (Book 02).

## What comes next

You can now change the page and react to events. Browsers also provide many other built-in capabilities: storage, URLs and history, timers, real-time connections, service workers and internationalisation. Chapter 8 surveys the browser APIs you will use most.

!!! summary "Chapter summary"
    - The DOM is a live tree of objects; JS can read and change it.
    - Select with `querySelector`, change with `textContent`/`classList`/attributes. Never `innerHTML` user input.
    - Events bubble; use event delegation; use `preventDefault` for forms.
    - Use `defer`/modules for scripts; avoid layout thrashing; use `requestAnimationFrame`.
    - Use IntersectionObserver/ResizeObserver instead of scroll/resize polling.
    - The "state → render" pattern is the core idea behind all UI frameworks.

!!! exercise "Exercises"
    1. Complete the to-do app with HTML and CSS, add filters (all/active/done), and persist to localStorage.
    2. Add keyboard support: Esc clears the input; Delete key on a focused item removes it.
    3. Build an infinite-scroll list using IntersectionObserver and a public API.
    4. Explain event bubbling with a drawing, and why delegation works for items added later.

!!! quiz "Quiz"
    1. A list has 1,000 rows, each with its own click listener. Explain event delegation and why it is better here.
    2. Why is `el.innerHTML = "<li>" + userComment + "</li>"` dangerous? What should you use instead?
    3. Three scripts: `<script defer src=a.js>`, `<script defer src=b.js>`, `<script async src=c.js>`. Which order do `a` and `b` run in, and when can `c` run?
    4. This loop is slow: `for (const el of items) { el.style.height = el.offsetWidth / 2 + "px"; }`. Why, and how do you fix it?
    5. A form submit handler calls `fetch` but the page reloads before the request finishes. What did the developer forget?
