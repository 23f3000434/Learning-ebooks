# Testing Backends, and a Complete Production-Style API

## Where we are

Chapters 1–8 built every part of a backend. This chapter makes it trustworthy: testing at the right levels (unit, integration with a real database, end-to-end), basic observability with logs, metrics and traces, and a guided project ("ShopLite") that combines APIs, PostgreSQL, authentication, caching, jobs and real-time updates into one production-style service.

Ideas this chapter uses:

- **Test pyramid / trophy**: many fast tests of logic, a solid layer of integration tests, and a few end-to-end tests of critical journeys (Book 02, Chapter 9).
- **Test container**: a real database started in Docker for tests, so tests run against the same engine as production.
- **Trace**: a record of one request's path through services, with timings for each step.

## Part 1: Testing backends

### What to test

| Level | What | Tools |
|---|---|---|
| **Unit** | Pure business logic: pricing rules, validators, state transitions | Vitest |
| **Integration** | Repositories against a **real** database; services with real DB and fake external APIs | Vitest + Testcontainers / Docker Postgres |
| **API (HTTP)** | Full request → response through routes, middleware, auth, DB | `app.request()` (Hono), Supertest (Express) |
| **Contract** | Your API still matches the OpenAPI spec; your clients of other APIs match theirs | Schemathesis, Pact |
| **End-to-end** | Critical journeys across frontend + backend | Playwright |
| **Load** | Behavior under expected and peak traffic | k6, Artillery, autocannon (Book 07) |

!!! tip "Test against a real database"
    Mocking the database hides the bugs that matter most: wrong SQL, missing constraints, transaction behavior, migrations that fail. Run PostgreSQL in Docker for tests (Testcontainers starts one automatically), apply migrations, and isolate tests with transactions rolled back after each test or a fresh schema per test file.

### Example: API tests with a real database

```typescript
// tests/products.test.ts
import { describe, it, expect, beforeAll, afterAll, beforeEach } from "vitest";
import { PostgreSqlContainer, type StartedPostgreSqlContainer } from "@testcontainers/postgresql";
import { createApp } from "../src/app";
import { migrate, resetDb, createTestUserSession } from "./helpers";

let pg: StartedPostgreSqlContainer;
let app: ReturnType<typeof createApp>;

beforeAll(async () => {
  pg = await new PostgreSqlContainer("postgres:17").start();
  process.env.DATABASE_URL = pg.getConnectionUri();
  await migrate();
  app = createApp();
}, 60_000);
afterAll(async () => { await pg.stop(); });
beforeEach(async () => { await resetDb(); });

describe("POST /api/products", () => {
  it("creates a product for an admin", async () => {
    const cookie = await createTestUserSession({ role: "admin" });
    const res = await app.request("/api/products", {
      method: "POST",
      headers: { "Content-Type": "application/json", Cookie: cookie },
      body: JSON.stringify({ name: "Red Runner", pricePaise: 499900, stock: 10 }),
    });
    expect(res.status).toBe(201);
    expect(await res.json()).toMatchObject({ name: "Red Runner", pricePaise: 499900 });
  });

  it("rejects invalid prices with 400 and field details", async () => {
    const cookie = await createTestUserSession({ role: "admin" });
    const res = await app.request("/api/products", {
      method: "POST", headers: { "Content-Type": "application/json", Cookie: cookie },
      body: JSON.stringify({ name: "X", pricePaise: -5, stock: 1 }),
    });
    expect(res.status).toBe(400);
  });

  it("forbids non-admins", async () => {
    const cookie = await createTestUserSession({ role: "customer" });
    const res = await app.request("/api/products", {
      method: "POST", headers: { "Content-Type": "application/json", Cookie: cookie },
      body: JSON.stringify({ name: "Y", pricePaise: 100, stock: 1 }),
    });
    expect(res.status).toBe(403);
  });
});
```

### Testing external integrations

- Wrap each external service (payments, email, AI) behind an **interface** you own (`PaymentGateway`), so tests can inject a fake.
- Use provider **sandboxes** in staging and a few E2E tests.
- Record/replay HTTP (Polly.js, nock) sparingly; they drift from reality.

### Testing concurrency

Write tests that fire concurrent requests (e.g., 20 parallel purchases of an item with stock 5) and assert exactly 5 succeed. These catch race conditions that sequential tests never find.

## Part 2: Observability basics for every backend

Before going to production, every service needs:

1. **Structured logs** with request IDs, user IDs (not personal data), durations, errors.
2. **Metrics**: request rate, error rate, latency percentiles (p50/p95/p99) per route — the **RED** method (Rate, Errors, Duration). Plus saturation of resources (DB pool usage, CPU, memory, queue depth).
3. **Traces**: OpenTelemetry instrumentation to see where time goes across services and DB calls.
4. **Health endpoints**: `/health/live` (process is up) and `/health/ready` (dependencies reachable; used by load balancers to route traffic).
5. **Error tracking** (Sentry) with releases.
6. **Alerts** on symptoms users feel (error rate, latency SLO burn), not on every CPU spike.

Book 07 covers observability in depth.

!!! challenge "Checkpoint: an integration test with a real database"
    Write an integration test that starts PostgreSQL (Testcontainers or Docker Compose), runs migrations, calls `POST /orders` through the HTTP layer, and asserts both the response and the rows in the database. You are ready to continue if the test passes from a clean machine with one command and cleans up after itself.

## Part 3: Guided project — "ShopLite" API

Build a complete, production-style backend that combines the whole book. Recommended stack: **Node.js 22+, TypeScript, Hono, PostgreSQL, Drizzle, Redis, BullMQ, Zod, Pino, Vitest, Docker Compose**.

### Features

1. **Accounts**: signup, email verification, login/logout with sessions (HttpOnly cookies), password reset, roles (customer, admin).
2. **Catalog**: products with categories, search (PostgreSQL full-text + trigram), cursor pagination, admin CRUD with optimistic concurrency (ETag/version).
3. **Cart and orders**: cart stored server-side; checkout creates an order in a transaction with atomic stock decrement; idempotency keys on checkout.
4. **Payments**: integrate a payment provider sandbox (Stripe test mode or Razorpay test mode); webhook confirms payment and moves the order to `paid`.
5. **Jobs**: order confirmation email (via a dev mail catcher like Mailpit), nightly abandoned-cart job.
6. **Uploads**: product images via pre-signed URLs to MinIO; worker generates thumbnails.
7. **Caching**: product detail cache-aside with invalidation.
8. **Security**: rate-limited login, authorization tests, secure headers, CORS allow-list, input validation everywhere.
9. **Docs**: OpenAPI generated from Zod schemas; interactive docs at `/docs`.
10. **Ops**: health endpoints, structured logs, graceful shutdown, Dockerfile, Docker Compose for local dev.

### Suggested database schema

```text
users(id, email UNIQUE, name, password_hash, role, email_verified_at, created_at)
sessions(id_hash PK, user_id FK, expires_at, created_at, user_agent, ip)
categories(id, slug UNIQUE, name)
products(id, slug UNIQUE, name, description, price_paise, stock, category_id FK,
         version, search tsvector GENERATED, created_at, updated_at, deleted_at)
product_images(id, product_id FK, key, width, height, position)
carts(id, user_id UNIQUE FK, updated_at)
cart_items(cart_id FK, product_id FK, qty, PK(cart_id, product_id))
orders(id, user_id FK, status, total_paise, payment_intent_id, idempotency_key UNIQUE(user_id, key), created_at)
order_items(order_id FK, product_id FK, qty, unit_price_paise)
order_events(id, order_id FK, from_status, to_status, actor, at)
webhook_events(id PK = provider event id, type, payload jsonb, processed_at)
```

### Docker Compose for local development

```yaml
# compose.yaml
services:
  db:
    image: postgres:17
    environment: { POSTGRES_PASSWORD: dev, POSTGRES_DB: shoplite }
    ports: ["5432:5432"]
    volumes: [pgdata:/var/lib/postgresql/data]
  redis:
    image: redis:7
    ports: ["6379:6379"]
  minio:
    image: minio/minio
    command: server /data --console-address ":9001"
    environment: { MINIO_ROOT_USER: dev, MINIO_ROOT_PASSWORD: devpassword }
    ports: ["9000:9000", "9001:9001"]
  mailpit:
    image: axllent/mailpit
    ports: ["8025:8025", "1025:1025"]
volumes:
  pgdata:
```

### Milestones

| Milestone | Done when |
|---|---|
| 1. Skeleton | App boots, config validated, health checks, logging, error handler, tests run in CI |
| 2. Catalog | Product CRUD with validation, pagination, search, migrations, repository tests |
| 3. Auth | Signup/login/logout/reset with sessions; authorization tests pass |
| 4. Cart & checkout | Transactional order creation; concurrency test proves no overselling; idempotency works |
| 5. Payments | Sandbox payment + verified webhook moves orders to paid; duplicate webhooks are harmless |
| 6. Jobs & uploads | Emails sent from a worker; image thumbnails generated |
| 7. Hardening | Rate limits, cache, OpenAPI docs, Dockerfile, load test baseline recorded |

Book 08 deploys this API to a VPS and to AWS; Book 09 runs a security review on it; Book 13 extends it into a full-stack product.

## What comes next

Book 05 is complete: you can build a production-style backend. The next question is how to design backends that serve millions of users: scaling, caching, queues, consistency and reliability. Book 06 covers backend system design.

!!! summary "Book 05 summary"
    You understand what a backend does and the request lifecycle; you can build layered, validated, well-logged HTTP APIs in TypeScript; design REST APIs with correct semantics, idempotency and versioning; use PostgreSQL deeply (SQL, modeling, indexes, transactions, migrations); implement authentication and authorization safely; use Redis, background jobs, object storage, email and webhooks; deliver real-time updates with polling, Server-Sent Events and WebSockets; and test it all against real infrastructure. Next: **Book 06 — Backend System Design.**

!!! quiz "Quiz"
    1. Why are tests against a real PostgreSQL more valuable than tests with a mocked repository for queries and transactions?
    2. A test suite shares one database and tests pass alone but fail when run in parallel. Give two fixes.
    3. What three numbers would you put on a dashboard for every endpoint (the RED method)?
    4. An order request is slow. Logs show nothing unusual. What does a distributed trace show that logs do not?
    5. In ShopLite, which operations must be idempotent, and why?
