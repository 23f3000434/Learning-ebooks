# What a Backend Does, and How a Server Handles a Request

## Where we are

Books 01–04 built everything that runs in the browser. Every one of them assumed a server on the other side: answering `fetch` calls, validating forms, storing data and checking who the user is. This book builds that server. It starts with what a backend is responsible for and what happens inside a server for each request, building on HTTP (Book 00, Chapter 6) and the event loop (Book 01, Chapter 6).

How this book is built:

- Chapters 1–3: servers and APIs (request handling, building APIs, API design).
- Chapters 4–5: databases (SQL, modelling, indexes, transactions).
- Chapter 6: authentication and authorization.
- Chapters 7–8: supporting systems (caching, jobs, files, email, webhooks, real-time).
- Chapter 9: testing, observability and a complete project.

Ideas this chapter uses:

- **HTTP request and response**: method, path, headers and body in; status, headers and body out (Book 00, Chapter 6).
- **Event loop**: one JavaScript thread runs callbacks one at a time while I/O waits happen elsewhere (Book 01, Chapter 6).
- **Environment variable**: a named value given to a process by its environment, used for configuration and secrets (Book 00, Chapter 9).

## The problem

The browser cannot be trusted and cannot hold shared data. If two users buy the last pair of shoes, someone must decide who gets it. If a user claims "I am an admin", someone must check. Prices, inventory, messages, and payments must live somewhere permanent and shared. That "somewhere" is the **backend**.

## First principle: the backend is the trusted authority over shared state

The backend:

1. **Owns the data** — stores it durably and shares it between users and devices.
2. **Enforces rules** — validation, permissions, business logic (you cannot transfer more money than you have).
3. **Integrates** — talks to other services: payment providers, email, AI models, other company systems.
4. **Does work clients should not** — heavy processing, scheduled jobs, secrets.

**Never trust the client.** Anything the browser or mobile app sends can be faked: prices, user IDs, roles, quantities. The backend must check everything.

## The request lifecycle

```text
Client ──HTTPS──► Load balancer / reverse proxy (TLS termination, routing)
                        │
                        ▼
                 Application server (your code)
                   1. Parse request (method, path, headers, body)
                   2. Middleware: logging, request ID, CORS, rate limiting, auth (who is this?)
                   3. Routing: find the handler for METHOD + PATH
                   4. Validation: is the input well-formed?
                   5. Authorization: is this user allowed to do this?
                   6. Business logic: apply rules
                   7. Data access: database, cache, other services
                   8. Build response: status, headers, body (JSON)
                   9. Error handling: convert failures into proper responses
                        │
                        ▼
                 Database / cache / queues / external APIs
```

Every backend framework in every language implements this same flow. Learn it once, and Express, Fastify, Hono, NestJS, Django, FastAPI, Spring, Rails, Go's net/http all look familiar.

## A server from scratch (no framework)

Node.js includes an HTTP server. Seeing it without a framework shows what frameworks do:

```javascript
// server.mjs
import { createServer } from "node:http";

const products = [{ id: "1", name: "Red Runner", pricePaise: 499900 }];

const server = createServer(async (req, res) => {
  const url = new URL(req.url, `http://${req.headers.host}`);
  console.log(req.method, url.pathname);

  if (req.method === "GET" && url.pathname === "/products") {
    res.writeHead(200, { "Content-Type": "application/json" });
    return res.end(JSON.stringify(products));
  }

  if (req.method === "POST" && url.pathname === "/products") {
    let body = "";
    for await (const chunk of req) body += chunk;      // the body arrives as a stream
    const data = JSON.parse(body);
    const product = { id: String(products.length + 1), ...data };
    products.push(product);
    res.writeHead(201, { "Content-Type": "application/json" });
    return res.end(JSON.stringify(product));
  }

  res.writeHead(404, { "Content-Type": "application/json" });
  res.end(JSON.stringify({ error: "Not found" }));
});

server.listen(3000, () => console.log("http://localhost:3000"));
```

```bash
node server.mjs
curl localhost:3000/products
curl -X POST localhost:3000/products -H "Content-Type: application/json" -d '{"name":"Blue Trail","pricePaise":599900}'
```

Problems a framework solves: routing with parameters (`/products/:id`), body parsing with size limits, validation, middleware chains, error handling, typing. And this code has serious flaws: no validation (`JSON.parse` of bad input crashes the handler), data in memory (lost on restart, not shared between processes), no auth.

!!! challenge "Checkpoint: a server with no framework"
    Write a Node.js HTTP server using only `node:http` with two routes: `GET /health` returning JSON and `POST /echo` that parses a JSON body and returns it, with 400 for invalid JSON and 404 for unknown paths. You are ready to continue if `curl` tests of all four cases return the right status codes.

## How Node.js handles many users at once

Node runs your JavaScript on **one thread** with an **event loop** (Book 01). While one request waits for the database, Node handles other requests. This makes Node excellent for **I/O-bound** work (APIs, proxies, real-time) and handles thousands of concurrent connections with little memory.

The catch: **CPU-bound** work in a request handler (big JSON processing, image resizing, synchronous crypto, giant loops) blocks **every other request** on that process. Solutions: worker threads, background job queues, or a service in a language better suited to CPU work.

To use multiple CPU cores, run **multiple Node processes** (one per core) behind a load balancer — via containers/Kubernetes replicas, PM2 cluster mode, or the platform.

## Other backend languages (brief map)

| Language | Typical frameworks | Strengths |
|---|---|---|
| **TypeScript/Node.js** (also Bun, Deno) | Express, Fastify, Hono, NestJS | Same language as frontend; huge ecosystem; great for APIs and real-time |
| **Python** | FastAPI, Django, Flask | AI/ML ecosystem, data, fast development |
| **Go** | net/http, Gin, Echo, Chi | Simple, fast, great concurrency, small binaries; infrastructure and high-throughput services |
| **Java/Kotlin** | Spring Boot, Quarkus, Ktor | Enterprise, mature ecosystem, strong performance |
| **C#** | ASP.NET Core | Enterprise, Windows/Azure ecosystems, very fast |
| **Rust** | Axum, Actix | Maximum performance and safety; steeper learning |
| **Ruby / PHP / Elixir** | Rails / Laravel / Phoenix | Productivity; Phoenix for massive real-time |

This book uses **TypeScript on Node.js** so you can be full-stack in one language. Every concept transfers.

## Stateless servers

A key design rule: **application servers should be stateless**. Do not keep user sessions, uploaded files, or important data in the server's memory or local disk. Store them in a database, cache (Redis), or object storage (S3). Then:

- Any server instance can handle any request.
- You can add or remove instances freely (horizontal scaling, Book 06).
- A crash or deploy loses nothing.

## Configuration and the twelve-factor app

The **Twelve-Factor App** principles describe how to build backends that deploy cleanly. The most important ones:

1. **Config in environment variables**, not in code (database URLs, API keys, feature switches). Different per environment (dev, staging, prod).
2. **Backing services as attached resources**: the database is just a URL; swap it without code changes.
3. **Stateless processes** (above).
4. **Logs as event streams**: write to stdout; the platform collects them.
5. **Dev/prod parity**: run the same database type locally (Docker) as in production.
6. **Disposability**: start fast, shut down gracefully (finish in-flight requests on SIGTERM).

```typescript
// config.ts — validate env vars at startup; fail fast if missing
import { z } from "zod";

const Env = z.object({
  NODE_ENV: z.enum(["development", "test", "production"]).default("development"),
  PORT: z.coerce.number().default(3000),
  DATABASE_URL: z.string().url(),
  REDIS_URL: z.string().url().optional(),
  SESSION_SECRET: z.string().min(32),
});
export const env = Env.parse(process.env);
```

!!! danger "Never commit secrets"
    Keep `.env` files out of Git (`.gitignore`). Commit a `.env.example` with fake values. In production, use the platform's secret manager (Book 08, Book 09). If a secret is ever committed, **rotate it immediately** — deleting the commit is not enough.

## What comes next

A raw `node:http` server quickly becomes repetitive: parsing, routing, validation and error handling for every route. Chapter 2 builds APIs properly with a framework, a layered structure, schema validation, one error strategy and structured logging.

!!! summary "Chapter summary"
    - The backend is the trusted authority: owns data, enforces rules, integrates services. Never trust the client.
    - Request lifecycle: parse → middleware → route → validate → authorize → logic → data → respond → handle errors.
    - Node handles many concurrent I/O requests on one thread; CPU-heavy work blocks everyone.
    - Keep servers stateless; config in environment variables, validated at startup.

!!! exercise "Exercises"
    1. Run the no-framework server; send a malformed JSON body and observe what happens. Fix it with try/catch and a 400 response.
    2. Add a `GET /products/:id` route by parsing the path manually. Notice how quickly this gets messy.
    3. Add a 2-second synchronous loop in one route and call another route at the same time. Observe the blocking.

!!! quiz "Quiz"
    1. A Node server handles 1,000 requests per second, each waiting 50 ms on the database and using 1 ms of CPU. Roughly how many requests are in progress at once, and why can one thread handle them?
    2. One endpoint computes a 200 ms image resize synchronously. What happens to every other request while it runs, and what are two fixes?
    3. The server stores logged-in users in an in-memory `Map`. What breaks when you run two instances behind a load balancer?
    4. Why should configuration be validated at startup rather than when first used?
    5. A client sends `{"role": "admin"}` in a profile-update request. Which principle from this chapter applies, and what must the server do?
