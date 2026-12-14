# I/O, Network, Caching and Concurrency Optimizations

## Where we are

Chapter 3 fixed database queries. This chapter covers the rest of a request's waiting time: network round trips and connection reuse, payload sizes and compression, caching strategies for performance (building on Book 05, Chapter 7), concurrency and parallelism in a single process, and serverless cold starts. It ends with a checklist for any slow endpoint.

Ideas this chapter uses:

- **Keep-alive**: reusing a TCP/TLS connection for many requests instead of opening a new one each time (Book 00, Chapter 4).
- **Concurrency limit**: the maximum number of operations allowed in flight at once, to avoid overloading a dependency.
- **Cold start**: the extra delay when a serverless platform must start a new instance (load code, initialise) before handling a request.

## Part 1: Network and I/O efficiency

### Reuse connections

Opening a new TCP + TLS connection for every outbound HTTP call adds 1–3 round trips. Use **keep-alive** connection pools:

```typescript
import { Agent, setGlobalDispatcher } from "undici";
setGlobalDispatcher(new Agent({ keepAliveTimeout: 30_000, connections: 100 }));
// Node's global fetch uses undici; this tunes its pool
```

Same for databases (pools), Redis (persistent clients), and gRPC (long-lived channels).

### Reduce round trips

- **Batch**: one call for 100 items instead of 100 calls (`GET /users?ids=1,2,3`, `MGET` in Redis, `ANY($1)` in SQL).
- **Pipeline** Redis commands (send many without waiting for each reply).
- **Co-locate**: put services and their databases in the same region and availability zone where latency matters; cross-region calls cost 50–150+ ms each.
- **Avoid chatty service graphs**: a request that hops through 6 services pays 6× network latency and 6× failure chances.

### Payload size and serialization

- Return only needed fields; paginate lists; avoid deeply nested duplicated objects.
- Compress responses (Brotli/gzip) — usually at the reverse proxy/CDN.
- For internal high-volume traffic, binary formats (**Protocol Buffers**, MessagePack) are smaller and faster to parse than JSON.
- **Stream** large responses (exports, files, AI tokens) instead of building them in memory.

```typescript
// Streaming a large CSV export from Postgres without loading it all into memory
import { pipeline } from "node:stream/promises";
import QueryStream from "pg-query-stream";

app.get("/exports/orders.csv", async (c) => {
  const client = await pool.connect();
  const stream = client.query(new QueryStream("SELECT id, total_paise, created_at FROM orders WHERE user_id = $1", [userId]));
  // transform rows → CSV lines → response body (framework-specific)
  // ensure client.release() when the stream ends or errors
});
```

### Timeouts and hedging

- Timeouts on all I/O (Book 06).
- **Hedged requests** for tail latency: if a read has not returned by the p95 time, send a duplicate to another replica and use the first answer (only for idempotent reads; costs extra load — limit it).

## Part 2: Caching strategies for performance

Caching basics were covered in Books 04–06. Performance-focused patterns:

### Multi-level caching

```text
request ─► L1: in-process LRU (microseconds, per instance, small, short TTL)
        ─► L2: Redis (sub-millisecond, shared)
        ─► source: database / service
```

L1 removes network hops for the hottest keys (configuration, feature flags, hot products). Keep L1 TTLs short to bound staleness across instances, or invalidate via pub/sub.

### Request coalescing (single-flight)

When many concurrent requests miss the same key, only one should fetch it:

```typescript
const inFlight = new Map<string, Promise<unknown>>();

export async function singleFlight<T>(key: string, fn: () => Promise<T>): Promise<T> {
  const existing = inFlight.get(key);
  if (existing) return existing as Promise<T>;
  const p = fn().finally(() => inFlight.delete(key));
  inFlight.set(key, p);
  return p;
}

// usage inside cache-aside on miss:
const product = await singleFlight(`product:${id}`, () => repo.findById(id));
```

Across instances, use a short Redis lock or stale-while-revalidate so only one instance recomputes.

### Stale-while-revalidate on the server

Store values with a soft TTL (serve normally) and a hard TTL (must refresh). After the soft TTL, serve the stale value immediately and refresh in the background. Users never wait for recomputation of popular keys.

### Precomputation

Move expensive work from read time to write time or to background jobs: precomputed feeds, aggregated dashboards, search indexes, rendered HTML fragments, materialized views. The read path becomes a lookup.

### What not to cache

Data needing strong consistency at the moment of decision (available balance, inventory when placing an order, permissions after revocation — or cache with very short TTL and explicit invalidation), highly personalized data with low reuse, and anything whose cache key would explode in cardinality.

!!! challenge "Checkpoint: remove sequential waits"
    Write an endpoint that calls three independent mock services (100, 150 and 200 ms) sequentially. Measure it, then run the calls concurrently with a concurrency limit, then add a 60-second cache for one of them. You are ready to continue if your measurements show about 450 ms, then about 200 ms, then lower on cache hits.

## Part 3: Concurrency and parallelism

### Concurrency limits protect everyone

Unbounded parallelism overloads dependencies (DB, third-party APIs with rate limits). Bound it:

- `p-limit` / semaphores for fan-out within a request.
- Worker concurrency settings for queues.
- Server-level concurrency limits / load shedding to stay in the healthy zone (Book 06).

### Use all CPU cores

One Node process uses one core for JavaScript. On a 4-core machine/container, run 4 processes (Kubernetes replicas, PM2 cluster, or Node's `cluster` module), or size containers at 1 vCPU each and scale horizontally. Set container CPU limits consistently with this.

### Choose the right tool for CPU-heavy services

If a service is fundamentally CPU-bound (image/video processing, heavy computation, high-throughput parsing), consider Go, Rust, Java, or native modules/WASM for that component, with Node as the orchestrator. Do this only after profiling proves the CPU work dominates.

## Part 4: Serverless and cold starts

Serverless functions (AWS Lambda, Cloud Run, Vercel/Netlify functions) start new instances on demand. A **cold start** (loading runtime and code, initializing clients) adds latency — from ~100 ms to several seconds.

Mitigations: small bundles (tree-shake, avoid huge SDKs), lazy-initialize rarely used clients, initialize shared clients outside the handler (reused across invocations), use provisioned concurrency / minimum instances for latency-critical endpoints, prefer lighter runtimes (Node, Go) over heavy ones, and use connection poolers/HTTP-based database drivers (serverless functions can create connection storms).

## Part 5: Language-agnostic checklist for a slow endpoint

1. Trace one slow request: which span takes the time — DB, external call, CPU?
2. DB: query count (N+1?), slowest query plan, pool wait time.
3. External calls: sequential when they could be parallel? Missing timeouts? Could be cached or moved async?
4. CPU: profile — serialization, templating, crypto, regex, logging?
5. Payload: size of response and of data fetched from the DB.
6. Contention: locks, hot rows, pool saturation, event loop delay.
7. Infrastructure: CPU throttling in containers, noisy neighbors, cross-region hops, GC pauses.

## What comes next

You can now find and fix performance problems in development. In production you need to see them as they happen, across many services. Chapter 5 covers observability: structured logs, metrics, traces and alerts that work.

!!! summary "Chapter summary"
    - Reuse connections; batch and pipeline; co-locate; avoid chatty hops.
    - Shrink payloads; compress; consider binary formats internally; stream large data.
    - Multi-level caches, single-flight coalescing, stale-while-revalidate, precomputation.
    - Bound concurrency; use all cores via multiple processes; choose other languages for proven CPU hotspots.
    - Manage serverless cold starts and connection storms.

!!! exercise "Exercises"
    1. Measure latency of 100 sequential outbound HTTP calls with and without keep-alive.
    2. Implement L1 (lru-cache) + L2 (Redis) caching with single-flight, and load-test cache-miss storms.
    3. Convert an in-memory CSV export of 1M rows into a streamed one and compare peak memory.

!!! quiz "Quiz"
    1. A service calls an external API over HTTPS with a new connection each time. The round trip is 40 ms. How much latency does connection setup add per request, and what is the fix?
    2. An endpoint returns 5 MB of JSON for a list view that shows 20 items. Name three fixes.
    3. `Promise.all` is used to fetch 5,000 items from an API in parallel. What goes wrong, and what should you do?
    4. A Lambda function has 1.2 s cold starts because it loads a large SDK and connects to the database. Name three mitigations.
    5. Using the checklist, what is the first thing to check for an endpoint that became slow yesterday?
