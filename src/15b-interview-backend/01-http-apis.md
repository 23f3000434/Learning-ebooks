# HTTP and API Design

## Where we are

Book 15A covered frontend interviews. Book 15B covers backend and system design interviews in the same format: questions with model answers by level, each pointing back to the chapter that teaches it (Books 05–09). Use it to find and fill gaps.

How this book is built:

- Chapter 1: HTTP and API design (Book 00, Chapter 6; Book 05, Chapters 2–3, 6 and 8).
- Chapter 2: databases and SQL (Book 05, Chapters 4–5).
- Chapter 3: Node.js, caching, queues and performance (Books 05–07).
- Chapter 4: distributed systems and system design cases (Book 06).
- Chapter 5: DevOps, cloud and security (Books 08–09).

Ideas this chapter uses:

- **Idempotency**: repeating a request has the same effect as doing it once (Book 05, Chapter 3).
- **Status codes**: the HTTP response classes 2xx, 3xx, 4xx and 5xx (Book 00, Chapter 6).

A typical backend interview loop has: coding (data structures and practical problems), backend fundamentals (this book), system design (mid/senior), and behavioral (Book 15C). Tags: **[J]** junior, **[M]** mid-level, **[S]** senior.

## HTTP

### Q1. Explain the structure of an HTTP request and response. [J]

A request has a method (GET, POST...), a target path with query string, headers (Host, Authorization, Content-Type, Accept, Cookie...) and an optional body. A response has a status code, headers (Content-Type, Cache-Control, Set-Cookie...) and an optional body. HTTP/1.1 is text over TCP; HTTP/2 uses binary frames and multiplexes many requests over one connection; HTTP/3 runs over QUIC (UDP), avoiding TCP head-of-line blocking.

### Q2. What do GET, POST, PUT, PATCH and DELETE mean? Which are idempotent? [J]

GET reads; POST creates or triggers actions; PUT replaces a resource; PATCH partially updates; DELETE removes. **Safe** methods (GET, HEAD, OPTIONS) do not change state. **Idempotent** methods (GET, PUT, DELETE, plus the safe ones) have the same effect whether called once or many times. POST and PATCH are not idempotent by default — use idempotency keys for safe retries of POSTs like payments.

### Q3. Explain common status codes. [J]

200 OK; 201 Created (with Location); 204 No Content; 301/308 permanent redirect; 302/307 temporary; 304 Not Modified; 400 Bad Request (malformed); 401 Unauthorized (not authenticated); 403 Forbidden (authenticated but not allowed); 404 Not Found; 409 Conflict (state conflict, duplicate); 422 Unprocessable (validation failed, used by some APIs); 429 Too Many Requests; 500 Internal Server Error; 502 Bad Gateway; 503 Service Unavailable; 504 Gateway Timeout.

### Q4. How does HTTPS work? [M]

TLS provides encryption, integrity and server authentication. In the TLS 1.3 handshake the client and server agree on algorithms and perform an ephemeral Diffie–Hellman key exchange to derive session keys (forward secrecy); the server proves its identity with a certificate chain signed by a trusted certificate authority and a signature over the handshake. Then data is encrypted with fast symmetric ciphers (AES-GCM or ChaCha20-Poly1305).

### Q5. What are cookies and their security attributes? [J/M]

Small key-value pairs set by servers (`Set-Cookie`) and sent back automatically by browsers. Attributes: `HttpOnly` (not readable by JavaScript), `Secure` (HTTPS only), `SameSite=Lax|Strict|None` (cross-site sending rules, CSRF defense), `Domain` and `Path` (scope), `Max-Age`/`Expires` (lifetime), and the `__Host-` prefix to lock a cookie to one host.

### Q6. Explain HTTP caching. [M]

`Cache-Control` directives: `max-age` (browser freshness), `s-maxage` (shared caches like CDNs), `no-cache` (store but revalidate), `no-store` (never store), `private`/`public`, `stale-while-revalidate`. Validators `ETag` and `Last-Modified` let clients revalidate with `If-None-Match` / `If-Modified-Since` and get `304 Not Modified`. `Vary` tells caches which request headers change the response.

## API design

### Q7. What makes a good REST API? [J/M]

Resource-oriented URLs with nouns (`/orders/123/items`), correct methods and status codes, consistent JSON naming, pagination for lists, filtering and sorting via query parameters, a consistent error format, versioning strategy, idempotency for retries, authentication and authorization on every endpoint, rate limits, and documentation (OpenAPI). Predictability matters more than purity.

### Q8. How do you design pagination? Offset vs cursor? [M]

Offset pagination (`?page=3&limit=20` → `OFFSET 40`) is simple and allows jumping to pages, but gets slower on deep pages (the database scans skipped rows) and shows duplicates or skips when data changes. Cursor (keyset) pagination (`?after=<opaque cursor>` → `WHERE (created_at, id) < ($1, $2) ORDER BY created_at DESC, id DESC LIMIT 20`) is fast at any depth and stable under inserts; it cannot jump to arbitrary pages. Use cursors for feeds and large datasets.

### Q9. How do you version an API? [M]

URL versioning (`/v1/`) is explicit and common; header or media-type versioning keeps URLs clean; date-based versions (per-client pinned versions) are used by some large API providers. Most important: avoid breaking changes — add fields rather than change or remove them; deprecate with notice, sunset headers and usage monitoring; keep old versions alive long enough for clients to migrate.

### Q10. What is an idempotency key and how do you implement it? [M]

A unique client-generated key sent with a non-idempotent request (`Idempotency-Key: 7f3c…`). The server stores the key with the request hash and the response. If the same key arrives again, it returns the stored response instead of performing the action twice. Implement with a unique constraint on the key (scoped per user), store the in-progress state to handle concurrent duplicates, and expire keys after a period (for example 24 hours).

### Q11. REST vs GraphQL vs gRPC? [M]

REST: simple, cacheable with HTTP, universal — the default for public APIs. GraphQL: clients request exactly the fields they need from a typed schema in one round trip — good for varied clients and complex UIs; needs care with N+1 queries (DataLoader), query cost limits and caching. gRPC: binary Protocol Buffers over HTTP/2 with generated clients and streaming — efficient service-to-service communication; not natively usable from browsers without a proxy.

### Q12. How should API errors look? [J/M]

Consistent and machine-readable, with the right status code: `{ "error": { "code": "VALIDATION_FAILED", "message": "Human-readable summary", "details": [{ "field": "email", "issue": "invalid format" }], "requestId": "…" } }`. Many APIs adopt RFC 9457 Problem Details. Never leak stack traces or internal details; include a request ID for support.

### Q13. How do you handle long-running operations in an API? [M]

Return `202 Accepted` with a job resource (`/jobs/123`) the client can poll, or notify via webhooks, SSE or WebSockets. Process in a background worker with a queue; make the job idempotent; store status and progress; allow cancellation.

### Q14. How do you design webhooks? [M/S]

Send signed requests (HMAC over the payload and a timestamp, with a per-customer secret) so receivers can verify authenticity and reject replays; include an event ID and type; retry with exponential backoff on failures; expect and document at-least-once delivery so receivers deduplicate by event ID; provide a dashboard to see and replay deliveries; let customers rotate secrets.

### Q15. How do you rate limit an API? [M]

Choose keys (API key, user, IP, or combinations) and limits per endpoint class. Algorithms: fixed window (simple, bursty at window edges), sliding window (smoother), token bucket (allows controlled bursts, common), leaky bucket (smooth output). Implement in a shared store such as Redis with atomic operations (Lua scripts) or at the API gateway. Return `429` with `Retry-After` and rate-limit headers.

!!! challenge "Checkpoint: design an endpoint aloud"
    Answer aloud: "Design the API for creating and listing comments on a post", covering URL design, methods, status codes, validation, pagination, authorization and errors. You are ready to continue if your answer covered cursor pagination, 401 versus 403, and a consistent error format without prompting.

## Authentication and authorization

### Q16. Authentication vs authorization? [J]

Authentication verifies who you are (login, tokens). Authorization decides what you can do (roles, permissions, ownership). Most real-world breaches involve broken authorization — checking that a user is logged in but not that they own the resource (IDOR).

### Q17. Sessions vs JWTs? [M]

Sessions: a random ID in an HttpOnly cookie, state stored server-side (database or Redis) — easy to revoke, small cookie, requires a store lookup. JWTs: signed, self-contained tokens verifiable without a lookup — convenient across services, but hard to revoke before expiry and easy to misuse (algorithm confusion, storing in localStorage, long expiry). Common pattern: sessions for first-party web apps; short-lived JWT access tokens plus rotating refresh tokens for mobile apps and service-to-service.

### Q18. Explain OAuth 2.0 and OpenID Connect. [M/S]

OAuth 2.0 is a framework for **delegated authorization**: a user grants an application limited access (scopes) to their resources at another service, and the application receives an access token. The Authorization Code flow with **PKCE** is the standard for web and mobile apps. OpenID Connect adds **authentication** on top: an ID token (a JWT) with the user's identity — used for "Sign in with Google" and enterprise SSO.

### Q19. How do you store passwords? [J]

Never in plain text or with fast hashes (MD5, SHA-256). Use a slow, salted, memory-hard password hashing algorithm — **Argon2id** (preferred), scrypt or bcrypt — with parameters tuned to take tens to hundreds of milliseconds. Add rate limiting on login, breached-password checks, and offer MFA or passkeys.

### Q20. How do you implement role-based access control? [M]

Define roles and permissions as data (`admin: [orders:read, orders:refund]`), assign roles to users (often per organization/tenant), and check permissions in a single policy layer on every request — plus **object-level** checks (does this order belong to this user's tenant?). For complex rules, use attribute-based policies or a policy engine (OPA, Cedar). Test the matrix of roles × actions × ownership.

## Real-time communication

### Q21. Compare short polling, long polling, Server-Sent Events and WebSockets. [M]

Short polling: the client asks every N seconds; simple and cacheable (ETags make "no change" a cheap `304`) but delayed and wasteful at high frequency. Long polling: the server holds the request until data arrives or a timeout, then the client asks again with a cursor; near real-time over plain HTTP. **SSE**: one long-lived HTTP response with `Content-Type: text/event-stream`; server → client only; built-in browser reconnection and resume via `Last-Event-ID`; works with normal HTTP auth, HTTP/2 multiplexing and proxies (disable buffering). **WebSockets**: an HTTP `Upgrade` to a persistent two-way connection of frames; lowest latency both ways, but you design the message protocol, reconnection and heartbeats. Choose the simplest that fits: polling for slow-changing data, SSE for one-way pushes (notifications, progress, AI tokens), WebSockets for genuinely bidirectional traffic (chat, collaboration, games).

### Q22. How do you secure a WebSocket endpoint? [M/S]

Use `wss://` only. Authenticate the handshake (session cookie, or a short-lived single-use ticket — never a long-lived token in the URL, which ends up in logs). **Check the `Origin` header** against an allow-list, because browsers send cookies with WebSocket handshakes and CORS does not apply (otherwise any site can hijack the user's socket: cross-site WebSocket hijacking). Authorize every subscription and action, not only the connection, and re-check or close sockets on logout or permission changes. Validate every message against a schema, limit message size, rate-limit per user, and apply backpressure to slow consumers.

### Q23. How do you scale WebSocket or SSE connections to millions of users? [S]

Connections are long-lived state on specific servers. Keep servers otherwise stateless and fan out through a pub/sub broker (Redis pub/sub or Streams, NATS, Kafka): a message is persisted, published to a channel, and every server delivers it to its local subscribers. Tune for connection count (file descriptors, memory per connection, event-loop efficiency), set load balancer idle timeouts above the heartbeat interval, scale on connections and memory rather than only CPU, and drain servers gracefully on deploy so clients reconnect with jitter instead of all at once. Clients resync from the database after reconnect, so the socket is only a fast notification path. Track presence with TTL keys refreshed by heartbeats. Managed services (Ably, Pusher, API Gateway WebSockets, Durable Objects) remove most of this work.


## What comes next

Chapter 2 covers the database questions that nearly every backend interview includes: SQL, indexes, transactions, isolation, modelling and scaling.

!!! quiz "Quiz"
    1. Which HTTP methods are idempotent, and why does that matter for retries?
    2. When do you return 400, 401, 403, 404, 409 and 422?
    3. Why is cursor pagination better than offset pagination for large, changing lists?
    4. Compare session cookies and JWTs for a web app's authentication.
    5. How would you version a public API, and what counts as a breaking change?
