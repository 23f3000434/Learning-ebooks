# API Design: REST, GraphQL, gRPC and Good Contracts

## Where we are

Chapter 2 built endpoints that work. This chapter designs them as contracts: clients you do not control will depend on them, so they must be consistent, safe to retry and able to evolve without breaking anyone. It covers REST in practice, pagination and filtering, idempotency and concurrency control, versioning, OpenAPI, GraphQL, gRPC and webhooks.

Ideas this chapter uses:

- **Idempotent methods**: methods where repeating a request has the same effect as sending it once (Book 00, Chapter 6).
- **ETag**: a version identifier for a resource, returned in a header and sent back to detect changes (Book 04, Chapter 5).
- **Breaking change**: a change that makes existing clients fail, such as removing a field or changing its type.

## The problem

An API is a **contract**. Once mobile apps, partner companies or other teams depend on it, changing it is expensive — old app versions stay installed for years. A well-designed API is predictable, hard to misuse, and can evolve without breaking clients.

## First principle: design from the consumer's point of view

Start from what the client needs to do (use cases), not from your database tables. Then make the API **consistent** (same patterns everywhere), **explicit** (clear errors, clear types), and **evolvable** (add without breaking).

## REST in practice

**REST** models the system as **resources** (nouns) identified by URLs, manipulated with HTTP methods (verbs).

| Action | Method + path | Success status |
|---|---|---|
| List products | `GET /products` | 200 |
| Get one product | `GET /products/{id}` | 200 (404 if missing) |
| Create a product | `POST /products` | 201 + `Location` header |
| Replace a product | `PUT /products/{id}` | 200 or 204 |
| Partially update | `PATCH /products/{id}` | 200 |
| Delete | `DELETE /products/{id}` | 204 (idempotent: deleting again → 204 or 404) |
| Sub-resources | `GET /orders/{id}/items` | 200 |
| Actions that are not CRUD | `POST /orders/{id}/cancel`, `POST /payments/{id}/refunds` | 200/201/202 |

Naming rules: plural nouns (`/products`), lowercase with hyphens (`/gift-cards`), no verbs in paths except for genuine actions, nesting at most one or two levels.

### Status codes that matter

| Code | Meaning | Use when |
|---|---|---|
| 200 OK | Success with body | Reads, updates |
| 201 Created | New resource created | POST that creates |
| 202 Accepted | Accepted for async processing | Long jobs (return a job URL) |
| 204 No Content | Success, no body | DELETE, some updates |
| 304 Not Modified | Cached copy still valid | Conditional GET |
| 400 Bad Request | Malformed or invalid input | Validation failures |
| 401 Unauthorized | Not authenticated (who are you?) | Missing/invalid session or token |
| 403 Forbidden | Authenticated but not allowed | Permission denied |
| 404 Not Found | Resource does not exist (or you may not know it exists) | Also use instead of 403 to avoid leaking existence |
| 409 Conflict | State conflict | Duplicate email, version conflict |
| 412 Precondition Failed | `If-Match` ETag mismatch | Optimistic concurrency |
| 422 Unprocessable Content | Well-formed but semantically invalid | Some teams use for validation errors |
| 429 Too Many Requests | Rate limited | Include `Retry-After` |
| 500 Internal Server Error | Bug or unexpected failure | Never intentionally |
| 502/503/504 | Upstream failure / unavailable / timeout | Infrastructure problems |

### Filtering, sorting, pagination, field selection

```text
GET /products?category=shoes&minPrice=1000&sort=-createdAt&limit=20&cursor=eyJpZCI6IjEyMyJ9
GET /products?fields=id,name,pricePaise
```

- Use cursor pagination for large or changing lists; return `nextCursor`.
- Cap `limit` (e.g., max 100) to protect the server.
- Allow-list sortable and filterable fields (never pass user input straight into SQL `ORDER BY`).

### Idempotency

An operation is **idempotent** if doing it twice has the same effect as once. `GET`, `PUT`, `DELETE` are idempotent by definition; `POST` is not. Networks fail *after* the server processed a request but *before* the client got the response — so clients retry. For non-idempotent operations that matter (payments, orders), support an **Idempotency-Key** header:

```text
POST /payments
Idempotency-Key: 5f1c9a4e-2b7d-4c1e-9f0a-3e8b6d2c1a77

Server: if key seen before → return the stored response; else process, store (key → response), return.
```

Store keys with an expiry (e.g., 24 hours), scoped per user.

### Optimistic concurrency with ETags

Two admins edit the same product. Without protection, the last save silently overwrites the first ("lost update").

```text
GET /products/7          → 200, ETag: "v12"
PATCH /products/7        If-Match: "v12"   → 200, ETag: "v13"
PATCH /products/7        If-Match: "v12"   → 412 Precondition Failed (someone else changed it)
```

Implement with a `version` column incremented on each update (`UPDATE ... WHERE id = $1 AND version = $2`).

### Versioning and evolution

- **Additive changes are safe**: new optional fields, new endpoints, new optional parameters.
- **Breaking changes**: removing/renaming fields, changing types or meaning, making optional fields required, changing error formats.
- Clients should **ignore unknown fields** (tolerant reader).
- Version when you must break: in the URL (`/v2/products`) — simplest and most common — or via headers/dates (`Stripe-Version: 2026-10-01`).
- **Deprecate** with notice: `Deprecation` and `Sunset` headers, docs, monitoring of who still calls old versions.

## Documenting APIs: OpenAPI

**OpenAPI** (formerly Swagger) is a standard machine-readable description of a REST API. From it you get interactive docs, generated client SDKs (TypeScript, Kotlin, Swift), contract tests, and mock servers. Generate it from your code (e.g., `@hono/zod-openapi`, NestJS Swagger, FastAPI does it automatically) so it never drifts from reality.

!!! challenge "Checkpoint: design a resource API"
    Write the endpoints, request bodies and response examples for an "orders" API: create, list with filters and cursor pagination, get one, cancel. Include the status codes and an idempotency key on create. You are ready to continue if a client could retry any request after a timeout without creating duplicates or corrupting data.

## GraphQL

**GraphQL** exposes one endpoint and a typed **schema**; clients ask for exactly the fields they need.

```graphql
type Product { id: ID!  name: String!  pricePaise: Int!  reviews(first: Int): [Review!]! }
type Query { product(id: ID!): Product  products(first: Int, after: String): ProductConnection! }
type Mutation { addToCart(productId: ID!, qty: Int!): Cart! }
```

```graphql
query { product(id: "7") { name pricePaise reviews(first: 3) { rating text } } }
```

| Strength | Cost |
|---|---|
| No over/under-fetching; one request per screen | **N+1 problem** in resolvers → use DataLoader batching |
| Strong typed schema, great tooling, introspection | HTTP caching is harder (POST to one URL) → persisted queries, client caches |
| Many clients with different needs share one API | Query cost/complexity limits needed to prevent abusive queries |
| Federation combines many services into one graph | More server complexity; authorization per field |

Use GraphQL when many different clients (web, iOS, Android, partners) need flexible views over many services. For a single web app with a BFF, REST or typed RPC is usually simpler.

## gRPC and RPC styles

**gRPC** uses Protocol Buffers (binary, schema-first) over HTTP/2: fast, strongly typed, supports streaming, generates clients in many languages. Ideal for **service-to-service** communication inside a backend (Book 06). Browsers need gRPC-web or **Connect**. **tRPC** gives end-to-end TypeScript types between a TS client and server with no schema files — excellent inside a TypeScript monorepo.

## Webhooks: APIs that call you

A **webhook** is an HTTP request a provider sends to **your** endpoint when an event happens (payment succeeded, email bounced, repository pushed). Design rules for receiving them:

1. **Verify the signature** (HMAC with a shared secret) — anyone can POST to your URL.
2. **Respond fast** (2xx within seconds); process asynchronously via a queue.
3. **Be idempotent**: providers retry; deduplicate by event ID.
4. **Do not trust order**: events may arrive out of order; fetch current state from the provider if needed.

Covered with code in the jobs and integrations chapter.

## API design checklist

- [ ] Resource-oriented, consistent naming and casing (`camelCase` JSON fields is common for JS clients).
- [ ] Correct methods and status codes; consistent error format.
- [ ] Validation with clear field-level errors.
- [ ] Pagination with limits; filtering/sorting allow-lists.
- [ ] Idempotency keys for important POSTs; ETags for concurrent edits.
- [ ] Authentication and authorization on every endpoint (deny by default).
- [ ] Rate limits with `429` and `Retry-After`.
- [ ] Times in ISO 8601 UTC; money as integer minor units + currency.
- [ ] OpenAPI docs generated from code; examples.
- [ ] Versioning and deprecation policy.

## What comes next

APIs need somewhere to store data permanently and query it efficiently. Chapter 4 introduces relational databases and SQL with PostgreSQL, the default database for most backends.

!!! summary "Chapter summary"
    - Design APIs as contracts from the consumer's perspective; be consistent and evolvable.
    - REST: resources + methods + status codes; cursor pagination; allow-listed filters.
    - Idempotency keys make retries safe; ETags prevent lost updates.
    - Additive changes are safe; version and deprecate for breaking changes.
    - OpenAPI for docs and SDKs; GraphQL for flexible multi-client data; gRPC for internal services.
    - Webhooks: verify, respond fast, process async, deduplicate.

!!! exercise "Exercises"
    1. Design the REST API (paths, methods, request/response bodies, status codes) for a library system: books, members, loans, reservations.
    2. Add idempotency-key support to an order creation endpoint using a database table.
    3. Implement ETag-based optimistic concurrency on product updates and test the 412 path.

!!! quiz "Quiz"
    1. Two admins edit the same product at the same time; the second save silently overwrites the first. How do ETags and `If-Match` prevent this, and what status does the server return?
    2. Is adding a new optional field to a JSON response a breaking change? Is renaming a field? Is adding a new required request field?
    3. Design the response for a cursor-paginated list, and explain why the cursor should be opaque to clients.
    4. Your payment provider sends the same webhook twice. What should your handler do to be safe?
    5. When is gRPC a better choice than REST, and why is it rarely used directly from browsers?
