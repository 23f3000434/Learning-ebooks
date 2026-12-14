# JavaScript Part 3: Asynchronous Code and the Event Loop

## Where we are

Chapter 5 explained how JavaScript code runs step by step. Real applications spend most of their time waiting for network responses, timers and user input. JavaScript runs on one main thread, so it cannot simply stop and wait. This chapter explains the event loop, promises and `async`/`await`, which every data-fetching example in this library uses.

Ideas this chapter uses:

- **Thread**: one sequence of instructions being executed; the browser runs your JavaScript on a single main thread (Book 00, Chapter 2).
- **I/O-bound work**: work that mostly waits on the network or disk rather than using the CPU (Book 00, Chapter 2).
- **Callback**: a function you pass to another function to be called later, for example when a timer fires (Chapter 5).

## The problem

JavaScript in the browser runs on **one main thread**. That same thread also handles clicks, scrolling and drawing the page. If your code waits 2 seconds for a network response by blocking the thread, the whole page freezes for 2 seconds: no clicks, no scrolling, nothing.

So JS needs a way to **start** slow work (network, timers, file reads), **keep going**, and **handle the result later**. That is **asynchronous** programming.

## First principle: one thread + a queue of tasks

JavaScript itself is single-threaded, but the environment (browser or Node) is not. The browser has other threads for networking, timers, and so on. The pieces:

```text
 ┌───────────────────────┐        ┌───────────────────────────────┐
 │   Call stack          │        │  Web APIs / Node APIs         │
 │ (JS runs here, one    │ ─────► │  timers, fetch/network,       │
 │  function at a time)  │ start  │  file system, DOM events      │
 └──────────▲────────────┘        └──────────────┬────────────────┘
            │                                    │ when done, queue callback
            │                     ┌──────────────▼────────────────┐
            │                     │ Microtask queue (promises)    │  ← higher priority
            │   event loop        ├───────────────────────────────┤
            └──────────────────── │ Task queue (timers, events,   │
                                  │ I/O callbacks)                │
                                  └───────────────────────────────┘
```

**The event loop** repeats forever:

1. Run the current script / task until the call stack is empty.
2. Run **all** microtasks (promise callbacks), including any new ones added meanwhile.
3. If it is time, let the browser **render** (style, layout, paint) — roughly every 16 ms at 60 Hz.
4. Take the **next task** from the task queue (a timer callback, a click handler, a network callback). Go to 1.

!!! simple "In simple words"
    JS does one thing at a time. Slow things are handed to the browser. When they finish, their callbacks wait in line. Whenever JS is free, it takes the next callback from the line. Promise callbacks get a VIP line that is always emptied first.

### Prove it to yourself

```javascript
console.log("1: script start");

setTimeout(() => console.log("5: timeout (task)"), 0);

Promise.resolve().then(() => console.log("3: promise (microtask)"));

queueMicrotask(() => console.log("4: microtask"));

console.log("2: script end");
```

Output: `1, 2, 3, 4, 5`. Even with 0 ms delay, the timeout waits until the script finishes and all microtasks run.

!!! warning "Long tasks freeze the page"
    If a click handler runs a loop that takes 500 ms, nothing else happens for 500 ms — the page cannot even repaint. This is measured by **INP** (Book 04). Break long work into chunks, use `scheduler.yield()` / `setTimeout` to give the browser a chance to render, or move it to a **Web Worker**.

## Callbacks (the old way)

A **callback** is a function you pass to be called later.

```javascript
setTimeout(() => console.log("later"), 1000);

button.addEventListener("click", (event) => { /* ... */ });
```

For sequences of async steps, callbacks nest into **"callback hell"**:

```javascript
getUser(id, (err, user) => {
  if (err) return handle(err);
  getOrders(user, (err, orders) => {
    if (err) return handle(err);
    getInvoice(orders[0], (err, invoice) => {
      // deeper and deeper...
    });
  });
});
```

Hard to read, easy to forget error handling. Promises fix this.

## Promises

A **Promise** is an object representing a value that will be available **in the future** (or an error). It is always in one of three states:

- **pending** — not finished yet
- **fulfilled** — finished with a value
- **rejected** — failed with a reason (an error)

Once fulfilled or rejected, it is **settled** and never changes.

```javascript
const p = new Promise((resolve, reject) => {
  setTimeout(() => {
    const ok = Math.random() > 0.5;
    ok ? resolve("data!") : reject(new Error("failed"));
  }, 1000);
});

p.then(value => console.log("Got", value))
 .catch(err => console.error("Error:", err.message))
 .finally(() => console.log("done either way"));
```

`.then` returns a **new promise**, so steps chain flatly:

```javascript
getUser(id)
  .then(user => getOrders(user))
  .then(orders => getInvoice(orders[0]))
  .then(invoice => show(invoice))
  .catch(handle);           // one catch handles an error from any step
```

## async / await (the modern way)

`async`/`await` is syntax on top of promises that lets async code read like normal top-to-bottom code.

```javascript
async function showInvoice(id) {
  try {
    const user = await getUser(id);          // pause this function until resolved
    const orders = await getOrders(user);
    const invoice = await getInvoice(orders[0]);
    show(invoice);
  } catch (err) {
    handle(err);                              // catches rejections from any await
  }
}
```

Key facts:

- An `async` function **always returns a promise**.
- `await` pauses **only that function**, not the whole program. The event loop keeps running other things.
- `await` can be used at the top level of ES modules.

### Sequential vs parallel — a very common performance bug

```javascript
// SLOW: sequential, total = 300 + 300 + 300 = 900 ms
const user = await fetchUser();
const products = await fetchProducts();
const banners = await fetchBanners();

// FAST: parallel, total ≈ 300 ms (the slowest one)
const [user2, products2, banners2] = await Promise.all([
  fetchUser(), fetchProducts(), fetchBanners(),
]);
```

Only make things sequential when one **depends** on the result of another. This is the same idea as "waterfalls" in frontend system design (Book 03).

### Promise combinators

| Method | Resolves when | Rejects when | Use for |
|---|---|---|---|
| `Promise.all([...])` | all fulfill (array of values) | **any** rejects (fails fast) | parallel work that all must succeed |
| `Promise.allSettled([...])` | all settle (array of `{status, value/reason}`) | never | parallel work where partial failure is OK |
| `Promise.race([...])` | the first to settle | the first to settle (if it is a rejection) | timeouts |
| `Promise.any([...])` | the first to **fulfill** | all reject | try several mirrors, use the fastest |

```javascript
// A timeout around any promise
function withTimeout(promise, ms) {
  const timeout = new Promise((_, reject) =>
    setTimeout(() => reject(new Error(`Timed out after ${ms} ms`)), ms));
  return Promise.race([promise, timeout]);
}
```

!!! challenge "Checkpoint: order the output"
    Predict the output order: `console.log("A"); setTimeout(() => console.log("B")); Promise.resolve().then(() => console.log("C")); console.log("D");`. Then run it. You are ready to continue if your order was right and you can name which queue each callback waited in.

## fetch: talking to servers

`fetch` is the built-in way to make HTTP requests (in browsers and in Node 18+).

```javascript
async function getProducts() {
  const res = await fetch("https://api.example.com/products?limit=20", {
    headers: { Accept: "application/json" },
  });
  if (!res.ok) {                                  // IMPORTANT: fetch does NOT reject on 404/500
    throw new Error(`HTTP ${res.status}`);
  }
  return res.json();                              // parse body as JSON (also async)
}

async function createOrder(order) {
  const res = await fetch("/api/orders", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(order),
    credentials: "include",                       // send cookies on cross-origin requests
  });
  if (!res.ok) {
    const problem = await res.json().catch(() => ({}));
    throw new Error(problem.message ?? `HTTP ${res.status}`);
  }
  return res.json();
}
```

!!! warning "fetch only rejects on network failure"
    A 404 or 500 is still a "successful" HTTP exchange, so the promise **fulfills**. Always check `res.ok` (true for 200–299) or `res.status`.

### Cancelling requests with AbortController

When a user types fast in a search box, older requests become useless — and worse, an old slow response can arrive **after** a newer one and show wrong results (a **race condition**). Cancel stale requests:

```javascript
let controller;

async function search(query) {
  controller?.abort();                       // cancel the previous request
  controller = new AbortController();
  try {
    const res = await fetch(`/api/search?q=${encodeURIComponent(query)}`,
                            { signal: controller.signal });
    renderResults(await res.json());
  } catch (err) {
    if (err.name === "AbortError") return;   // expected; ignore
    showError(err);
  }
}

// Built-in timeout:
fetch(url, { signal: AbortSignal.timeout(5000) });
```

### Retries with exponential backoff

Networks fail. For **safe/idempotent** requests, retry with increasing delays plus randomness (**jitter**) so thousands of clients do not retry at the same moment:

```javascript
async function fetchWithRetry(url, options = {}, retries = 3) {
  for (let attempt = 0; ; attempt++) {
    try {
      const res = await fetch(url, options);
      if (res.status >= 500 && attempt < retries) throw new Error(`HTTP ${res.status}`);
      return res;
    } catch (err) {
      if (attempt >= retries || err.name === "AbortError") throw err;
      const delay = 2 ** attempt * 300 + Math.random() * 200;   // ~300, 600, 1200 ms + jitter
      await new Promise(r => setTimeout(r, delay));
    }
  }
}
```

Do not blindly retry POSTs that create things (orders, payments) unless the server supports idempotency keys.

## Error handling patterns

```javascript
// Unhandled promise rejections are logged as errors and can crash Node processes.
// Always end a chain with catch, or use try/catch with await.

window.addEventListener("unhandledrejection", (e) => {
  reportToMonitoring(e.reason);          // last-resort logging (e.g., Sentry)
});
```

Show the user a helpful state for each case: **loading**, **empty**, **error (with retry)**, **success**. Every async UI has these four states. Forgetting the error and empty states is the most common beginner mistake.

## Streaming responses

Some responses arrive gradually (large files, server-sent events, AI chat answers). You can read them as they arrive:

```javascript
const res = await fetch("/api/chat", { method: "POST", body: JSON.stringify({ q }) });
const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
while (true) {
  const { value, done } = await reader.read();
  if (done) break;
  appendToChat(value);     // show tokens as they arrive
}
```

This is exactly how AI chat interfaces show text appearing word by word (Book 10).

## Web Workers: real parallelism in the browser

For heavy CPU work (image processing, parsing big files, encryption), use a **Web Worker** — a separate thread with its own event loop. It cannot touch the DOM; it communicates with messages.

```javascript
// main.js
const worker = new Worker(new URL("./worker.js", import.meta.url), { type: "module" });
worker.postMessage({ numbers: bigArray });
worker.onmessage = (e) => console.log("sum:", e.data);

// worker.js
self.onmessage = (e) => {
  const sum = e.data.numbers.reduce((a, b) => a + b, 0);
  self.postMessage(sum);
};
```

## Node.js uses the same model

Node.js also has a single JS thread with an event loop, plus a thread pool (libuv) for file system and some crypto work. That is why one Node process can handle thousands of concurrent connections — while it waits on the database for one request, it serves others. And why one CPU-heavy request (e.g., a huge JSON parse or a sync bcrypt) blocks **every** user on that process (Book 05/07).

## What comes next

You can now load data asynchronously. Next you need to put it on the page and react to the user. Chapter 7 covers the DOM (the live tree of page elements that JavaScript can change) and events (clicks, typing, submissions).

!!! summary "Chapter summary"
    - One JS thread; slow work is delegated; callbacks queue up; the event loop runs them.
    - Microtasks (promises) run before the next task and before rendering.
    - Promises: pending → fulfilled/rejected. `async`/`await` is promise syntax.
    - Run independent work in parallel with `Promise.all`.
    - `fetch` does not reject on HTTP errors — check `res.ok`. Use AbortController for cancellation and timeouts.
    - Retry idempotent requests with exponential backoff and jitter.
    - Every async UI needs loading, empty, error and success states.
    - Web Workers for CPU-heavy work.

!!! exercise "Exercises"
    1. Predict the output order of a script mixing `console.log`, `setTimeout`, `Promise.then`, and `await`.
    2. Write `sleep(ms)` returning a promise, and use it with `await`.
    3. Fetch users and posts from `https://jsonplaceholder.typicode.com` in parallel, then show each user's post count.
    4. Build a search box that debounces input and aborts stale requests.

!!! quiz "Quiz"
    1. Three independent API calls take 100 ms, 200 ms and 300 ms. How long does the code take with three sequential `await`s, and with `Promise.all`? What happens with `Promise.all` if the second call fails?
    2. `const res = await fetch("/api/user/9")` returns a 404. Does `fetch` reject? Write the check you need.
    3. A user types "ab" then "abc" quickly; the response for "ab" arrives after "abc" and overwrites the results. Name the bug and two ways to fix it.
    4. A loop does `while (Date.now() < start + 2000) {}` inside a click handler. What happens to timers, rendering and other clicks during those 2 seconds?
    5. Retrying failed requests: why use exponential backoff with jitter, and which requests must not be retried automatically?
