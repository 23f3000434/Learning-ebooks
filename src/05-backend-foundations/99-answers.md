# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## What a Backend Does, and How a Server Handles a Request

**Checkpoint.** Invalid JSON is the client's fault (400); an unknown path is 404; never let a parse error crash the process.

1. By Little's Law, about 1,000 × 0.051 s ≈ 51 requests in progress. Almost all of that time is waiting on I/O, during which the thread runs other requests' callbacks; CPU use is only about 1 second per second.
2. All other requests wait up to 200 ms, because the single JavaScript thread is busy. Move the work to a worker thread or a background job (or a separate service).
3. Each instance has its own `Map`, so a user logged in on instance A appears logged out on instance B. Keep session state in a shared store (database or Redis) so servers stay stateless.
4. A missing or invalid value then fails immediately at deploy time with a clear error, instead of hours later in production on the first request that needs it.
5. Never trust the client. The server must ignore fields the user may not change (allow-list fields with a schema) and decide roles itself.

## Building HTTP APIs with Node.js and TypeScript

**Checkpoint.** Different failures need different status codes: invalid shape (400), conflict with existing data (409), valid but against rules (422), and bugs (500).

1. The service layer: it is business logic independent of HTTP and storage; the repository only persists (backed by a database constraint for safety).
2. It can leak internals (SQL, file paths, stack details useful to attackers) and produces inconsistent messages that clients cannot rely on.
3. A request ID (to correlate), method and route with status code and duration, and the user or tenant ID where relevant (with secrets and personal data redacted).
4. Stop accepting new connections, finish in-flight requests (with a deadline), close database pools and other connections, then exit.
5. Browsers reject `*` together with credentials; it is not allowed by the CORS rules. Even without credentials, allowing every origin is too broad for a private API. Allow-list the specific origins.

## API Design: REST, GraphQL, gRPC and Good Contracts

**Checkpoint.** Creates need idempotency keys; cancel should be idempotent (cancelling twice leaves the order cancelled).

1. The client sends the ETag it read in `If-Match`; if the resource changed since then, the ETag no longer matches and the server responds `412 Precondition Failed`, so the client must reload and reapply.
2. Adding an optional response field is safe (clients ignore unknown fields). Renaming a field breaks clients reading the old name. Adding a required request field breaks existing clients that do not send it.
3. `{ "data": [...], "nextCursor": "eyJpZCI6...", "hasMore": true }`. Opaque cursors let the server change how pagination works internally (for example the sort key) without breaking clients.
4. Verify the signature, record the event ID and skip it if already processed (deduplicate), respond 2xx quickly, and process asynchronously and idempotently.
5. For internal service-to-service calls needing efficient binary encoding, strict schemas, streaming and generated clients. Browsers cannot use raw HTTP/2 framing that gRPC needs; gRPC-Web or Connect proxies are required.

## Relational Databases and SQL

**Checkpoint.** An inner join only returns customers that have matching orders; the left join keeps every customer and fills order columns with NULL.

1. Any comparison with NULL using `=` results in NULL (unknown), not true. Use `WHERE deleted_at IS NULL`.
2. Entering `' OR '1'='1` makes the condition always true and returns all users (or worse with stacked statements). Use parameters: `db.query("SELECT * FROM users WHERE email = $1", [email])`.
3. `SELECT o.*, SUM(o.total) OVER (PARTITION BY o.customer_id ORDER BY o.created_at) AS running_total FROM orders o ORDER BY o.customer_id, o.created_at;`
4. Up to 400 connections are requested; the database refuses connections beyond its limit, causing errors under load. Reduce pool sizes (for example 4 per instance), and/or add a connection pooler such as PgBouncer.
5. `timestamptz` stores an absolute instant (converted to UTC) and converts correctly for any time zone; `timestamp` without time zone is ambiguous, and strings sort and compare incorrectly.

## Data Modeling, Indexes, Transactions and ORMs

**Checkpoint.** The index scan reads only matching rows instead of the whole table; times typically drop from hundreds of milliseconds to under one.

1. The first and third. A composite index is sorted by `country` then `city`, so it helps queries that constrain the leftmost column(s); `city` alone is not sorted across countries.
2. An atomic conditional update: `UPDATE products SET stock = stock - 1 WHERE id = $1 AND stock > 0` and check the affected row count; or lock the row with `SELECT ... FOR UPDATE` inside a transaction (or optimistic locking with a version column).
3. The order is a historical record of what was agreed; the product's current price is different data. This is deliberate denormalisation (snapshotting).
4. 1 query for the orders + 50 for customers = 51: the N+1 problem. Fix with a join or eager loading (`include`), or one `WHERE id IN (...)` query.
5. Add `full_name` (expand); write to both columns and backfill old rows; switch reads to `full_name`; after all old app versions are gone, stop writing `name` and drop it (contract).

## Authentication and Authorization

**Checkpoint.** A server-side session can be revoked instantly because the server deletes it; a stateless token stays valid until it expires.

1. IDOR (insecure direct object reference). Scope the query to the user: `WHERE id = $1 AND customer_id = $currentUser` (or check ownership/permissions before returning).
2. JavaScript can read `localStorage`, so XSS can steal the token, and it cannot be revoked before expiry without extra infrastructure. An `HttpOnly` session cookie cannot be read by scripts and can be revoked by deleting the session.
3. Interception of the authorization code: only the client that created the code verifier can exchange the code for tokens, so a stolen code is useless.
4. 50 × 86,400 = 4.32 million guesses per day. Defences: rate limiting per account and per IP with backoff, MFA/passkeys, and checking passwords against breached-password lists.
5. RBAC: "editors can edit articles". Ownership: "authors can edit only their own drafts". A role check lets any editor-role user edit any article; an ownership (or attribute) check is needed to restrict to their own.

## Caching with Redis, Background Jobs, Files, Email and Webhooks

**Checkpoint.** Deleting the key on update avoids serving stale data; the TTL bounds how long any missed invalidation can last.

1. Cache stampede (thundering herd). Defences: a lock or single-flight so only one request recomputes, serving stale while refreshing, and TTL jitter or early refresh.
2. The user gets a second welcome email. Make the job idempotent: record that the email was sent (with a unique key per user and email type) and check before sending, or use the provider's idempotency features.
3. The file bytes do not pass through your servers (saving bandwidth, memory and time), uploads can be large and resumable, and your API only issues short-lived signed permissions.
4. The signature was computed over the exact raw bytes; parsing and re-serialising changes whitespace or key order. Verify against the raw request body before parsing.
5. Keys created at the same time (for example after a deploy or a cache flush) would all expire together, causing a synchronized burst of misses.

## Real-Time Communication: Polling, Long Polling, Server-Sent Events and WebSockets

**Checkpoint.** Event IDs plus `Last-Event-ID` let the server replay what the client missed.

1. Through a shared message bus: instance 1 publishes the message (for example to Redis pub/sub, NATS or Kafka) on a channel for user B or the room; instance 3, which holds B's connection, is subscribed and delivers it.
2. 10,000 / 2 = 5,000 requests per second. With ETags, unchanged responses are `304 Not Modified` with no body, and the server can answer from a cheap version check instead of building the response.
3. Every message is untrusted input from the network that can trigger work or reach other users; without validation and limits one client can crash the server, inject data or flood others.
4. The proxy is buffering the response. Disable buffering for the stream (for example `X-Accel-Buffering: no` for nginx or the proxy's setting) and send heartbeats.
5. A reconnect storm overloads servers and authentication. Clients must reconnect with exponential backoff and jitter; servers should drain connections gradually during deploys.

## Testing Backends, and a Complete Production-Style API

**Checkpoint.** One command, a clean database each run, and assertions on both the API and the stored data.

1. Mocks cannot catch SQL errors, constraint violations, transaction isolation issues, migration mistakes or query performance; a real database executes the same SQL as production.
2. Give each test (or worker) its own database or schema, or wrap each test in a transaction that is rolled back; never depend on data left by other tests.
3. Rate (requests per second), errors (error rate) and duration (latency percentiles).
4. The breakdown of time per step and per service (database queries, cache calls, external APIs) for that specific request, showing where the time went.
5. Creating orders and processing payment webhooks (retries and duplicate deliveries must not create duplicate orders or charges), plus background jobs such as sending confirmation emails.
