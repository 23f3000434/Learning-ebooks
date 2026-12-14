# What Happens When You Type a URL and Press Enter

## Where we are

Chapters 2–6 explained each layer separately: the machine, data formats, packets, DNS and HTTP. This chapter connects them by following a single page load from start to finish. When you later optimise a page (Book 04) or a server (Book 07), you will be shortening one of the steps listed here.

Ideas this chapter uses:

- **Round trip (RTT)**: the time for a message to reach the server and a reply to come back (Chapter 4). Most steps in a page load cost at least one.
- **TLS**: the encryption layer under HTTPS, which needs its own handshake before any HTTP request (Chapter 6).
- **HTML, CSS, JavaScript**: the three file types that make a web page: structure, styling and behaviour. Book 01 teaches them; here you only need to know that the browser downloads and processes them.

This is the most famous interview question in web engineering, because the answer touches *everything*. Now that you know computers, networks, DNS and HTTP, we can walk the full path. Learn this chapter deeply; you will come back to it in every book.

## The URL itself

```text
https://shop.example.com:443/products/shoes?color=red&size=9#reviews
\___/   \______________/\__/\_____________/\________________/\______/
scheme        host       port     path          query          fragment
```

- **Scheme**: which protocol (`https`).
- **Host**: which server (domain name).
- **Port**: which program (443 is the default for HTTPS, so usually hidden).
- **Path**: which resource on that server.
- **Query string**: extra parameters (`key=value` pairs joined by `&`).
- **Fragment**: a position inside the page. **Never sent to the server**; only the browser uses it.

Special characters must be **URL-encoded**: a space becomes `%20`, `&` inside a value becomes `%26`.

## Step-by-step

### 1. The browser parses the input

Is it a URL or a search term? If you typed `shoes`, the browser sends it to your search engine. If it is a URL without a scheme, the browser assumes `https://` (modern browsers try HTTPS first). If the site is on the **HSTS** list (a site that said "always use HTTPS for me"), the browser upgrades to HTTPS without even trying HTTP.

### 2. Check caches (maybe we do not need the network at all)

- Is there a **Service Worker** for this site? It can answer from its own cache (this is how offline web apps work).
- Is the page in the **HTTP cache** and still fresh (`Cache-Control: max-age`)? Then use it.
- Back/forward navigation may use the **bfcache** (a frozen snapshot of the whole page).

### 3. DNS lookup

Find the IP of `shop.example.com`: browser DNS cache → OS cache → recursive resolver → (root → TLD → authoritative) as in the DNS chapter. Result: say `203.0.113.10`. Often this IP belongs to a **CDN** edge server near you, not the origin server.

### 4. Open a connection

- For HTTP/1.1 or HTTP/2: **TCP three-way handshake** (1 round trip), then **TLS handshake** (1 round trip with TLS 1.3). The browser verifies the certificate.
- For HTTP/3: a **QUIC** handshake that does both together (1 round trip, or 0 for a returning visitor).

The browser and server also agree on the protocol version via **ALPN** (a field in the TLS handshake).

!!! note "Connection reuse"
    If the browser already has an open connection to this origin, it skips this whole step. That is why the second request to a site is faster.

### 5. Send the HTTP request

```http
GET /products/shoes?color=red&size=9 HTTP/2
Host: shop.example.com
Accept: text/html
Accept-Encoding: gzip, br, zstd
Cookie: session_id=...
User-Agent: ...
```

### 6. The request travels through the server side

A production request rarely hits one computer. A typical path:

```text
Browser
  -> CDN edge (e.g., Cloudflare, CloudFront)      cached? return it immediately
  -> Load balancer                               picks a healthy server
  -> Reverse proxy / API gateway (e.g., Nginx)   TLS, compression, rate limits, routing
  -> Application server (Node, Python, Go...)    your code runs here
       -> Cache (Redis)                          fast lookups
       -> Database (PostgreSQL)                  the source of truth
       -> Other services / queues / AI APIs
  <- builds the HTML (or JSON)
```

Your application code: parses the request, checks the session cookie (who is this user?), checks permissions, queries the database for red shoes in size 9, renders HTML (server-side rendering) or returns JSON, and sets headers like `Cache-Control`.

### 7. The response comes back

```http
HTTP/2 200
content-type: text/html; charset=utf-8
content-encoding: br
cache-control: private, max-age=0
```

The body is compressed (Brotli). The browser decompresses it as it arrives — it does **not** wait for the full response to start working.

### 8. The browser builds the page (the critical rendering path)

This is where frontend engineering lives (Books 01 and 04):

1. **Parse HTML → DOM.** The browser reads HTML top to bottom, building the **DOM** (Document Object Model), a tree of objects for every element.
2. **Discover resources.** It finds `<link rel="stylesheet">`, `<script>`, `<img>`, fonts. A **preload scanner** looks ahead and starts downloading them early. Each may need its own DNS/TCP/TLS if on a different origin.
3. **Parse CSS → CSSOM.** All CSS is turned into the CSS Object Model. CSS is **render-blocking**: the browser will not paint until it has the CSS (otherwise you would see unstyled flashes).
4. **Run JavaScript.** A normal `<script>` **blocks** HTML parsing: the browser stops, downloads, runs it, then continues. `defer` and `async` and `type="module"` avoid this.
5. **Render tree.** DOM + CSSOM combined into what should actually be visible (things with `display: none` are excluded).
6. **Layout (reflow).** Calculate the exact position and size of every box on the screen.
7. **Paint.** Fill in pixels: text, colors, borders, images, shadows — into layers.
8. **Composite.** The GPU combines layers into the final image on screen.

```text
HTML ──► DOM ──┐
               ├──► Render tree ──► Layout ──► Paint ──► Composite ──► pixels
CSS ──► CSSOM ─┘
JS can change DOM and CSSOM at any time → may trigger layout/paint again
```

### 9. The page becomes interactive

JavaScript attaches event listeners. In frameworks like React with server rendering, this is called **hydration**: the HTML is already visible, and JS "wakes it up" so clicks work. Then the app may fetch more data (more HTTP requests, often JSON from an API).

### 10. Measure

The browser records performance timings. The important user-centered metrics (**Core Web Vitals**, Book 04):

- **LCP** (Largest Contentful Paint): when the main content appeared. Good: ≤ 2.5 s.
- **INP** (Interaction to Next Paint): how fast the page responds to clicks/taps. Good: ≤ 200 ms.
- **CLS** (Cumulative Layout Shift): how much things jump around. Good: ≤ 0.1.

!!! challenge "Checkpoint: read a waterfall"
    Open any news site with DevTools open on the Network tab (disable the cache), and reload. For the main document request, hover over the timing bar and note the DNS, initial connection, SSL, waiting (TTFB) and content download times. You are ready to continue if you can say which of those phases was the longest and which step in this chapter it corresponds to.

## Where time goes (a realistic example)

A user in Mumbai, server in Virginia, no CDN, new visitor:

| Step | Time |
|---|---|
| DNS lookup (uncached) | 50 ms |
| TCP handshake (1 RTT ≈ 200 ms) | 200 ms |
| TLS 1.3 handshake (1 RTT) | 200 ms |
| Request + server processing (100 ms) + response first byte (1 RTT) | 300 ms |
| Download HTML, then CSS and JS (more round trips) | 400+ ms |
| Parse, run JS, render | 300 ms |
| **Total** | **~1.5 s+** |

Now put a **CDN** edge in Mumbai (RTT 10 ms) that terminates TLS and caches static files: the handshakes drop from 400 ms to ~20 ms. This simple table explains why CDNs, connection reuse, fewer round trips and smaller files are the core of web performance.

!!! interview "Interview tip"
    When asked this question, structure your answer by layers (browser → DNS → TCP/TLS → HTTP → server side → rendering) and then **go deep where the interviewer shows interest**. A frontend interviewer wants depth on parsing/rendering; a backend interviewer wants load balancers, servers, and databases; an infrastructure interviewer wants DNS, TCP, TLS and CDNs.

## What comes next

You can now trace a request through every layer. The next step is to see the systems on the other end: what parts a real application has (frontend, backend, database, caches) and which engineers build them. Chapter 8 gives that big picture.

!!! summary "Chapter summary"
    - URL = scheme + host + port + path + query + fragment (fragment is never sent).
    - Flow: parse → caches → DNS → TCP+TLS (or QUIC) → HTTP request → CDN/LB/proxy/app/cache/DB → response → parse HTML/CSS → JS → layout → paint → composite → hydrate.
    - Round trips dominate load time for distant users. CDNs and connection reuse are the biggest wins.

!!! exercise "Exercises"
    1. Open DevTools → Network, disable cache, reload a large site. Click the first request and open **Timing**. Identify DNS, connection, SSL, waiting (TTFB) and content download.
    2. Open DevTools → Performance, record a page load, and find the "Parse HTML", "Layout" and "Paint" events.
    3. Write your own full answer to "what happens when you type a URL" in under 400 words.

!!! quiz "Quiz"
    1. For `https://shop.com:8443/cart?id=7#reviews`, name each part and say which part is never sent to the server.
    2. A user's round-trip time to your server is 200 ms. DNS is already cached, the connection is new, and TLS 1.3 is used. The server takes 50 ms to produce the HTML. Estimate the time to first byte. How does it change with HTTP/3 over QUIC?
    3. Why does `<script src="app.js"></script>` in the `<head>` (without `defer` or `async`) delay the first paint of the page?
    4. A server-rendered React page appears fully drawn after 1 second, but clicking a button does nothing until 3 seconds. Which step explains this?
    5. The user presses Back and the previous page appears instantly, with its scroll position and form input intact. Which browser feature did this, and how is it different from the HTTP cache?
