# Browser APIs and Storage

## Where we are

Chapter 7 covered changing the page and handling events. Real applications also need to remember things between visits, keep state in the URL, stay updated in real time and work offline. This chapter surveys the browser APIs for these jobs and how to choose between them. Book 02 uses them through frameworks, and Book 03 designs systems with them.

Ideas this chapter uses:

- **Cookies**: small values the server asks the browser to store and send back with every request (Book 00, Chapter 6).
- **Asynchronous APIs**: many browser APIs return promises so they do not block the main thread (Chapter 6).
- **Persistent connection**: a single TCP connection kept open so the server can send data at any time, instead of answering one request (Book 00, Chapter 4).

The browser is a powerful platform with hundreds of built-in APIs. You do not need all of them. These are the ones you will use in real products and see in interviews.

## Storage: where can the browser keep data?

| Storage | Size | Lifetime | Sent to server? | API | Use for |
|---|---|---|---|---|---|
| **Cookies** | ~4 KB each | set by `Expires`/`Max-Age` | **Yes, on every request** | `document.cookie` / `Set-Cookie` | Session IDs, auth (HttpOnly) |
| **localStorage** | ~5–10 MB per origin | Until cleared | No | Sync key–value strings | Preferences, small cached data |
| **sessionStorage** | ~5 MB | Until the tab closes | No | Sync key–value strings | Per-tab temporary state |
| **IndexedDB** | Large (GBs, % of disk) | Until cleared / evicted | No | Async, transactional database | Offline data, big caches, files |
| **Cache API** | Large | Until cleared | No | Async Request→Response store | Service worker offline caching |
| **OPFS** (Origin Private File System) | Large | Until cleared | No | File system API | Fast file storage, SQLite in the browser |

```javascript
localStorage.setItem("theme", "dark");
localStorage.getItem("theme");          // "dark"
localStorage.removeItem("theme");

// Only strings! Serialize objects:
localStorage.setItem("cart", JSON.stringify(cart));
const saved = JSON.parse(localStorage.getItem("cart") ?? "[]");
```

!!! danger "Do not store auth tokens in localStorage"
    Any JavaScript on your page (including a compromised third-party script or an XSS bug) can read localStorage. Store session identifiers in **HttpOnly, Secure, SameSite** cookies, which JavaScript cannot read. More in Book 09.

!!! warning "localStorage is synchronous"
    Reading or writing big values blocks the main thread. Keep it small. For large data, use IndexedDB (with a helper library like `idb` or Dexie).

### Storage events and multiple tabs

```javascript
window.addEventListener("storage", (e) => {
  if (e.key === "logout") location.assign("/login");   // log out in all tabs
});

// Or the BroadcastChannel API for messaging between tabs:
const ch = new BroadcastChannel("app");
ch.postMessage({ type: "cart-updated" });
ch.onmessage = (e) => refreshCart();
```

## URL and History

```javascript
const url = new URL("https://shop.example.com/search?q=shoes&page=2");
url.searchParams.get("q");             // "shoes"
url.searchParams.set("page", "3");
url.toString();                        // ".../search?q=shoes&page=3"

// Change the URL without reloading (how client-side routers work)
history.pushState({ page: 3 }, "", "/search?q=shoes&page=3");
window.addEventListener("popstate", (e) => renderPage(e.state));   // back/forward buttons
```

!!! tip "Put UI state in the URL"
    Filters, search terms, sort order, the current tab and pagination belong in the URL. Then users can share links, bookmark, and use Back — and the page survives a reload. This is a frontend system design principle (Book 03).

The newer **Navigation API** (`navigation.navigate`, `navigate` event) gives cleaner control of navigations and is used by modern routers where supported.

## Timers

```javascript
const id = setTimeout(fn, 1000);  clearTimeout(id);
const iv = setInterval(fn, 1000); clearInterval(iv);
requestAnimationFrame(draw);              // before next paint (animations)
requestIdleCallback(lowPriorityWork);     // when the browser is idle
```

Timers in background tabs are throttled (often to once per second or less) to save battery.

## Page lifecycle and visibility

```javascript
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "hidden") {
    navigator.sendBeacon("/analytics", JSON.stringify(events));   // reliable send on leave
    pauseVideo();
  } else {
    refreshDataIfStale();
  }
});
```

Use `visibilitychange` (not `unload`/`beforeunload`) to save state and send analytics; mobile browsers often kill pages without firing `unload`.

## Network status

```javascript
navigator.onLine;                                  // rough: true/false
window.addEventListener("offline", showOfflineBanner);
window.addEventListener("online", syncPendingChanges);
```

## Clipboard, sharing and files

```javascript
await navigator.clipboard.writeText("Copied!");       // needs user gesture + HTTPS
await navigator.share?.({ title: "Look", url: location.href });   // native share sheet on mobile

// Reading a file the user picked
input.addEventListener("change", async () => {
  const file = input.files[0];
  if (file.size > 5 * 1024 * 1024) return alert("Max 5 MB");
  const text = await file.text();            // or file.arrayBuffer(), or URL.createObjectURL(file) for previews
});
```

## Notifications, geolocation, camera (permissions)

Powerful features need **user permission** and **HTTPS** (a **secure context**). Always ask in response to a user action, and explain why first.

```javascript
const pos = await new Promise((res, rej) =>
  navigator.geolocation.getCurrentPosition(res, rej, { enableHighAccuracy: false }));
console.log(pos.coords.latitude, pos.coords.longitude);

const permission = await Notification.requestPermission();
const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true });
```

!!! challenge "Checkpoint: save state that survives reloads"
    Build a small page whose filter settings (search text and a category) are stored in the URL query string, and whose "recently viewed" list is stored in `localStorage`. You are ready to continue if copying the URL into a new tab restores the same filters, and reloading keeps the recent list.

## Real-time communication

| Technology | Direction | How | Use for |
|---|---|---|---|
| **Polling** | Client asks repeatedly | `setInterval(fetch...)` | Simple, low-frequency updates |
| **Long polling** | Server holds the request until data exists | fetch → wait → respond → repeat | Legacy real-time |
| **Server-Sent Events (SSE)** | Server → client stream over HTTP | `new EventSource(url)` | Notifications, live feeds, AI token streaming |
| **WebSocket** | Two-way, persistent | `new WebSocket("wss://...")` | Chat, multiplayer, collaboration |
| **WebRTC** | Peer-to-peer audio/video/data | complex; needs signaling server | Video calls, screen sharing |
| **WebTransport** | Two-way over HTTP/3/QUIC | newer | Low-latency games/streaming |

```javascript
// Server-Sent Events
const es = new EventSource("/api/notifications");
es.onmessage = (e) => showNotification(JSON.parse(e.data));   // reconnects automatically

// WebSocket
const ws = new WebSocket("wss://chat.example.com/rooms/42");
ws.onopen = () => ws.send(JSON.stringify({ type: "join" }));
ws.onmessage = (e) => addMessage(JSON.parse(e.data));
ws.onclose = () => scheduleReconnect();                        // you must handle reconnects yourself
```

Book 02 Chapter 3 connects them to React's data cache, Book 05 Chapter 8 builds each one end to end (client and server), Book 03 covers choosing between them in frontend system design, and Book 06 covers scaling them.

## Service Workers and PWAs

A **Service Worker** is a script that runs in the background, separate from the page, and can **intercept every network request** of your site. This enables:

- **Offline support**: serve cached pages when there is no network.
- **Faster repeat visits**: serve assets from cache.
- **Push notifications** and **background sync**.

A site with a service worker and a **web app manifest** (`manifest.webmanifest` with name, icons, colors) can be installed like an app: a **PWA** (Progressive Web App).

```javascript
// register (main.js)
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js");
}

// sw.js — simple "network first, fall back to cache" for pages
self.addEventListener("fetch", (event) => {
  if (event.request.mode !== "navigate") return;
  event.respondWith(
    fetch(event.request)
      .then((res) => {
        const copy = res.clone();
        caches.open("pages-v1").then((c) => c.put(event.request, copy));
        return res;
      })
      .catch(() => caches.match(event.request).then(r => r ?? caches.match("/offline.html")))
  );
});
```

In practice, use a library like **Workbox** or your framework's PWA plugin; caching strategies (cache-first, network-first, stale-while-revalidate) are covered in Book 04.

## Web Components (brief)

The browser's native component model: **Custom Elements** (`<my-rating>`), **Shadow DOM** (encapsulated styles), and `<template>`/slots. They work in any framework. Used heavily for design systems shared across teams using different frameworks (e.g., Lit, Shoelace/Web Awesome).

```javascript
class StarRating extends HTMLElement {
  connectedCallback() {
    const value = Number(this.getAttribute("value") ?? 0);
    this.textContent = "★".repeat(value) + "☆".repeat(5 - value);
    this.setAttribute("role", "img");
    this.setAttribute("aria-label", `${value} out of 5 stars`);
  }
}
customElements.define("star-rating", StarRating);
// <star-rating value="4"></star-rating>
```

## Canvas, SVG and WebGL/WebGPU (brief)

- **SVG**: vector graphics as DOM elements; great for icons, charts, diagrams; accessible and stylable.
- **Canvas 2D**: draw pixels with JS; great for many moving objects, image editing, games.
- **WebGL / WebGPU**: GPU-accelerated 3D and compute in the browser; WebGPU even allows running small AI models in the browser.

## Internationalization (Intl)

```javascript
new Intl.NumberFormat("de-DE", { style: "currency", currency: "EUR" }).format(1234.5); // "1.234,50 €"
new Intl.DateTimeFormat("ja-JP", { dateStyle: "full" }).format(new Date());
new Intl.RelativeTimeFormat("en", { numeric: "auto" }).format(-1, "day");   // "yesterday"
new Intl.PluralRules("en").select(1);    // "one"
new Intl.ListFormat("en").format(["A", "B", "C"]);   // "A, B, and C"
```

Never build dates, currencies or plural words by string concatenation; locales differ in surprising ways.

## What comes next

You have now used most of JavaScript in the browser. As programs grow, the biggest source of bugs becomes passing the wrong shape of data between functions. Chapter 9 introduces TypeScript, which checks those shapes before the code runs.

!!! summary "Chapter summary"
    - Cookies (sent to server; HttpOnly for auth), localStorage (small, sync), IndexedDB (big, async), Cache API (service workers).
    - Keep shareable UI state in the URL; routers use the History/Navigation APIs.
    - Use `visibilitychange` and `sendBeacon` for saving and analytics.
    - Real-time: polling < SSE < WebSocket < WebRTC, chosen by direction and frequency.
    - Service Workers enable offline and PWAs.
    - Use Intl for numbers, dates, plurals and lists.

!!! exercise "Exercises"
    1. Store a theme preference in localStorage and sync it across tabs with the `storage` event.
    2. Make a product list whose search and sort live in the URL query string.
    3. Build a tiny live clock fed by a Server-Sent Events endpoint (you can use a public demo or a small Node server).
    4. Add a service worker that shows an offline page when the network is off (test with DevTools → Network → Offline).

!!! quiz "Quiz"
    1. You need to store a session token for API authentication. Compare `localStorage` with an `HttpOnly` cookie in terms of what an XSS bug can steal.
    2. A dashboard shows prices that change about once a second, and the client never sends anything back. SSE or WebSocket? Give two reasons.
    3. A chat app needs typing indicators in both directions. Which technology, and what must the client do when the connection drops?
    4. Why can `localStorage.setItem` inside a loop that saves 2 MB of data make the page stutter, and what is the alternative for large data?
    5. A service worker caches `app.js`. You deploy a new version, but users still run the old one. Explain why and name two fixes.
