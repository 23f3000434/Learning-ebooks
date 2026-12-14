# Building HTTP APIs with Node.js and TypeScript

## Where we are

Chapter 1 built a server by hand and showed the request lifecycle. This chapter builds an API the way production teams do: a framework for routing and middleware, layers that separate HTTP from business logic and data access, schema validation at the edge (the same idea as Zod in Book 01, Chapter 9), consistent errors and structured logs.

Ideas this chapter uses:

- **Middleware**: functions that run for every request before or after the route handler (for example logging, authentication, CORS).
- **Schema validation**: checking that input data matches an expected shape at runtime (Book 01, Chapter 9).
- **Structured log**: a log line written as data (JSON fields) rather than free text, so it can be searched and aggregated.

## Choosing a framework

| Framework | Character |
|---|---|
| **Express** | The classic; minimal; enormous ecosystem; older design (v5 now handles async errors) |
| **Fastify** | Fast; schema-based validation and serialization; plugin system; great logging (Pino) |
| **Hono** | Small, very fast, Web-standard `Request`/`Response`; runs on Node, Bun, Deno, Cloudflare Workers, edge |
| **NestJS** | Opinionated, structured (modules, dependency injection, decorators); popular in enterprises |

This book uses **Hono** for examples because it uses Web standards (the same `Request`/`Response` as `fetch`), is type-safe, and runs anywhere. The patterns apply equally to the others.

## Project setup

```bash
mkdir shop-api && cd shop-api
npm init -y
npm install hono @hono/node-server zod @hono/zod-validator pino
npm install -D typescript tsx @types/node vitest
npx tsc --init
```

```json
// package.json (scripts)
{
  "type": "module",
  "scripts": {
    "dev": "tsx watch src/index.ts",
    "build": "tsc",
    "start": "node dist/index.js",
    "test": "vitest"
  }
}
```

## Structure: layers with clear responsibilities

```text
src/
├── index.ts              # start the server
├── app.ts                # create app, register middleware and routes
├── config.ts             # validated environment
├── routes/
│   └── products.ts       # HTTP layer: parse, validate, call service, map to response
├── services/
│   └── productService.ts # business logic: rules, orchestration (no HTTP details)
├── repositories/
│   └── productRepo.ts    # data access: SQL / ORM queries only
├── middleware/           # auth, request ID, error handling
├── lib/                  # db client, logger, errors
└── schemas/              # Zod schemas shared by routes (and maybe frontend)
```

**Why layers?** HTTP concerns (status codes, headers) stay in routes; business rules live in services (testable without HTTP); SQL lives in repositories (swappable, optimizable). This separation is the most important habit for maintainable backends.

## The app

```typescript
// src/app.ts
import { Hono } from "hono";
import { requestId } from "hono/request-id";
import { secureHeaders } from "hono/secure-headers";
import { cors } from "hono/cors";
import { productsRoutes } from "./routes/products";
import { errorHandler } from "./middleware/errors";
import { logger } from "./lib/logger";

export function createApp() {
  const app = new Hono();

  app.use("*", requestId());
  app.use("*", secureHeaders());
  app.use("/api/*", cors({ origin: ["https://shop.example.com"], credentials: true }));
  app.use("*", async (c, next) => {
    const start = performance.now();
    await next();
    logger.info({ reqId: c.get("requestId"), method: c.req.method, path: c.req.path,
                  status: c.res.status, ms: Math.round(performance.now() - start) }, "request");
  });

  app.get("/health", (c) => c.json({ ok: true }));
  app.route("/api/products", productsRoutes);

  app.onError(errorHandler);
  app.notFound((c) => c.json({ error: { code: "not_found", message: "Route not found" } }, 404));
  return app;
}
```

```typescript
// src/index.ts
import { serve } from "@hono/node-server";
import { createApp } from "./app";
import { env } from "./config";
import { logger } from "./lib/logger";

const server = serve({ fetch: createApp().fetch, port: env.PORT });
logger.info(`listening on ${env.PORT}`);

// Graceful shutdown: stop accepting, finish in-flight requests, close DB pools
process.on("SIGTERM", () => {
  server.close(async () => { /* await db.end(); */ process.exit(0); });
});
```

## Routes with validation

```typescript
// src/routes/products.ts
import { Hono } from "hono";
import { zValidator } from "@hono/zod-validator";
import { z } from "zod";
import * as productService from "../services/productService";

const ListQuery = z.object({
  q: z.string().trim().max(100).optional(),
  limit: z.coerce.number().int().min(1).max(100).default(20),
  cursor: z.string().optional(),
});

const CreateProduct = z.object({
  name: z.string().trim().min(1).max(200),
  description: z.string().max(5000).default(""),
  pricePaise: z.number().int().positive(),
  stock: z.number().int().min(0),
});

export const productsRoutes = new Hono()
  .get("/", zValidator("query", ListQuery), async (c) => {
    const query = c.req.valid("query");
    const page = await productService.list(query);
    return c.json(page);
  })
  .get("/:id", async (c) => {
    const product = await productService.getById(c.req.param("id"));
    return c.json(product);                         // service throws NotFoundError if missing
  })
  .post("/", zValidator("json", CreateProduct), async (c) => {
    const product = await productService.create(c.req.valid("json"));
    return c.json(product, 201, { Location: `/api/products/${product.id}` });
  });
```

Validation at the edge means everything after it can trust the shape of the data. Invalid input gets a **400** with details, never a crash.

!!! challenge "Checkpoint: layered endpoint"
    Implement `POST /products` with a route that validates input with a schema, a service that applies one business rule (for example price must be positive and names unique), and a repository (in memory is fine). You are ready to continue if invalid input returns 400 with field errors, the rule violation returns 409 or 422, and an unexpected exception returns a generic 500 without a stack trace in the response.

## Errors: one consistent strategy

Define application error types and convert them to HTTP responses in **one** place:

```typescript
// src/lib/errors.ts
export class AppError extends Error {
  constructor(public status: number, public code: string, message: string, public details?: unknown) {
    super(message);
  }
}
export class NotFoundError extends AppError {
  constructor(what: string) { super(404, "not_found", `${what} not found`); }
}
export class ConflictError extends AppError {
  constructor(message: string) { super(409, "conflict", message); }
}
export class ForbiddenError extends AppError {
  constructor() { super(403, "forbidden", "You do not have permission to do this"); }
}
```

```typescript
// src/middleware/errors.ts
import type { ErrorHandler } from "hono";
import { AppError } from "../lib/errors";
import { logger } from "../lib/logger";

export const errorHandler: ErrorHandler = (err, c) => {
  if (err instanceof AppError) {
    return c.json({ error: { code: err.code, message: err.message, details: err.details } }, err.status as 400);
  }
  logger.error({ err, reqId: c.get("requestId") }, "unhandled error");
  // Never leak stack traces or internal messages to clients
  return c.json({ error: { code: "internal", message: "Something went wrong",
                           requestId: c.get("requestId") } }, 500);
};
```

Error response shape, consistently everywhere:

```json
{ "error": { "code": "validation_failed", "message": "Invalid request",
             "details": { "pricePaise": ["Expected positive number"] } } }
```

(Many APIs use the standard **RFC 9457 Problem Details** format: `type`, `title`, `status`, `detail`, `instance`, with `Content-Type: application/problem+json`.)

## The service layer

```typescript
// src/services/productService.ts
import * as repo from "../repositories/productRepo";
import { NotFoundError, ConflictError } from "../lib/errors";

export async function getById(id: string) {
  const product = await repo.findById(id);
  if (!product) throw new NotFoundError("Product");
  return product;
}

export async function create(input: { name: string; description: string; pricePaise: number; stock: number }) {
  if (await repo.existsByName(input.name)) throw new ConflictError("A product with this name already exists");
  return repo.insert(input);
}

export async function list(q: { q?: string; limit: number; cursor?: string }) {
  const rows = await repo.list({ ...q, limit: q.limit + 1 });   // fetch one extra to know if there is more
  const hasMore = rows.length > q.limit;
  const items = rows.slice(0, q.limit);
  return { items, nextCursor: hasMore ? encodeCursor(items.at(-1)!) : null };
}
```

## Logging

Use **structured logging** (JSON lines) with a fast logger like **Pino**. Include a **request ID** in every log line so you can trace one request across logs (Book 07 covers observability).

```typescript
// src/lib/logger.ts
import pino from "pino";
export const logger = pino({
  level: process.env.LOG_LEVEL ?? "info",
  redact: ["req.headers.authorization", "req.headers.cookie", "*.password", "*.token"],
});
```

!!! warning "Never log secrets or sensitive personal data"
    Passwords, tokens, full card numbers, OTPs and health data must never appear in logs. Use redaction, and think before logging whole request bodies.

## Middleware you will almost always need

| Middleware | Purpose |
|---|---|
| Request ID | Correlate logs and errors |
| Logging | Method, path, status, duration |
| Security headers | HSTS, nosniff, frame protection (Book 09) |
| CORS | Allow specific browser origins to call the API |
| Body size limit | Prevent memory exhaustion from huge bodies |
| Rate limiting | Protect against abuse and brute force |
| Authentication | Identify the user from session cookie or token |
| Compression | Usually done by the reverse proxy/CDN instead |
| Timeouts | Abort requests that take too long |

### CORS explained

Browsers block a page on `https://shop.example.com` from reading responses from `https://api.example.com` unless the API says it is allowed (**Same-Origin Policy**). **CORS** (Cross-Origin Resource Sharing) headers grant permission:

```http
Access-Control-Allow-Origin: https://shop.example.com
Access-Control-Allow-Credentials: true
```

For non-simple requests (e.g., JSON POST with custom headers), the browser first sends an **OPTIONS preflight**. Never use `*` together with credentials; list exact origins. CORS is a browser protection for users — it does **not** protect your API from non-browser clients (curl, scripts).

## What comes next

You can now build endpoints correctly. The next question is what those endpoints should look like as a contract that other teams and clients depend on for years: resource design, pagination, idempotency, versioning and the choice between REST, GraphQL and gRPC. Chapter 3 covers API design.

!!! summary "Chapter summary"
    - Pick a framework (Express, Fastify, Hono, NestJS); the concepts are the same.
    - Layer the code: routes (HTTP) → services (logic) → repositories (data).
    - Validate all input at the edge with schemas; respond 400 on invalid input.
    - One error strategy: typed app errors mapped to consistent JSON in one handler; never leak internals.
    - Structured logs with request IDs and redaction; graceful shutdown; essential middleware; correct CORS.

!!! exercise "Exercises"
    1. Build the products API with an in-memory repository first; then write tests for the service layer.
    2. Add a `PATCH /api/products/:id` route with a partial schema; return 404 for unknown IDs.
    3. Add a simple in-memory rate limiter middleware (e.g., 100 requests per minute per IP) and test it with a loop of curl requests.

!!! quiz "Quiz"
    1. Where should a business rule like "a coupon can be used once per user" live: the route, the service or the repository? Why?
    2. An error handler returns `err.message` to clients for every error. Give two risks.
    3. Your logs show `Request failed` with no other context. What three fields should every request log line contain?
    4. During deploy, the process receives SIGTERM while 30 requests are in flight. What should graceful shutdown do?
    5. A frontend on `https://app.example.com` gets CORS errors calling your API. A teammate sets `Access-Control-Allow-Origin: *` with credentials. Why will this not work and why is it unsafe?
