# Profiling Node.js: CPU, Event Loop and Memory

## Where we are

Chapter 1 split latency into working and waiting. This chapter finds both in a Node.js service: CPU profiles and flame graphs for work, event-loop delay and async analysis for waiting, worker threads for CPU-heavy tasks, and heap snapshots for memory. It builds on the event loop (Book 01, Chapter 6) and on the single-thread risk shown in Book 05, Chapter 1.

Ideas this chapter uses:

- **Sampling profiler**: records the call stack many times per second; functions that appear in many samples are where CPU time goes.
- **Flame graph**: a picture of profiler samples where width is the share of time spent in a function and its callees.
- **Heap snapshot**: a dump of all objects in memory and the references between them, used to find what keeps memory alive.

## The problem

Metrics tell you an endpoint is slow or a process uses too much CPU or memory. They do not tell you **which line of code** is responsible. Profilers do.

## First principle: in Node, the event loop is the critical resource

Node runs your JavaScript on one thread. Every millisecond spent in synchronous code is a millisecond no other request can run. The single most important Node health signal is **event loop delay** (also called lag): how late scheduled callbacks run.

```typescript
import { monitorEventLoopDelay } from "node:perf_hooks";

const h = monitorEventLoopDelay({ resolution: 20 });
h.enable();
setInterval(() => {
  console.log({
    p50ms: h.percentile(50) / 1e6,
    p99ms: h.percentile(99) / 1e6,
    maxms: h.max / 1e6,
  });
  h.reset();
}, 10_000);
```

Healthy services show event loop delay p99 of a few milliseconds. Tens or hundreds of milliseconds mean **blocking work** — every request waits behind it. Export this as a metric and alert on it.

### Common event-loop blockers

| Blocker | Fix |
|---|---|
| `JSON.parse`/`JSON.stringify` of multi-MB payloads | Paginate; stream; smaller responses; streaming JSON parsers |
| Synchronous APIs: `fs.readFileSync`, `crypto.pbkdf2Sync`, `zlib.gzipSync` in handlers | Async versions (use the libuv thread pool) |
| Password hashing with pure-JS libraries | Native/async implementations (`@node-rs/argon2`, `bcrypt` native) |
| Big loops over large arrays (sorting/filtering 1M items) | Push to the database; paginate; worker threads |
| Catastrophic regex backtracking (ReDoS) | Safer regex (avoid nested quantifiers), input length limits, `re2` |
| Heavy template rendering / large SSR pages | Caching, streaming, fewer components |
| Logging with synchronous transports or giant objects | Async logger (Pino), log less |

## CPU profiling

### Quick start: built-in profiler

```bash
node --cpu-prof dist/index.js        # writes a .cpuprofile file on exit
# load it in Chrome DevTools → Performance (or https://www.speedscope.app)
```

Or attach DevTools to a running process:

```bash
node --inspect dist/index.js         # then open chrome://inspect → Profiler → Start
```

### Flame graphs

A **flame graph** shows sampled call stacks: the x-axis is the proportion of samples (time), the y-axis is stack depth. **Wide boxes at the top** are functions where CPU time is actually spent ("self time").

```text
|──────────────────────────────── handleRequest ─────────────────────────────────|
|───────── loadProducts ─────────|──────────────── renderResponse ───────────────|
|── pg query parse ──|           |────────── JSON.stringify (wide!) ──────────|  |
```

Reading: find the widest plateaus; trace down to see who called them; ask "is this work necessary? can it be done less often, later, or elsewhere?"

Tools: **0x** (`npx 0x dist/index.js` → interactive flame graph), **Clinic.js** (`clinic doctor`, `clinic flame`, `clinic bubbleprof` — diagnoses event loop, I/O and CPU issues), Linux `perf` with `--perf-basic-prof` for system-level profiles, and continuous profilers in production (Pyroscope/Grafana, Datadog, Parca).

### Profile under realistic load

Profiles of idle services are useless. Run a load generator while profiling:

```bash
npx autocannon -c 50 -d 30 http://localhost:3000/api/products
```

## Async and I/O analysis

Much backend slowness is **waiting**, which CPU profilers do not show. Use:

- **Distributed tracing** (next chapters) to see time per DB call and external call within a request.
- **`clinic bubbleprof`** to visualize async operations.
- Timing wrappers around suspicious calls (log durations > threshold).

### Sequential awaits — the most common async performance bug

```typescript
// 3 independent calls run one after another: 120 + 80 + 150 = 350 ms
const user = await getUser(id);
const orders = await getOrders(id);
const recs = await getRecommendations(id);

// Parallel: ~150 ms
const [user2, orders2, recs2] = await Promise.all([getUser(id), getOrders(id), getRecommendations(id)]);
```

Also watch for awaits inside loops:

```typescript
for (const id of ids) results.push(await fetchItem(id));          // N sequential round trips

const results2 = await Promise.all(ids.map(fetchItem));            // parallel (but unbounded!)
// Bound concurrency to protect dependencies:
import pLimit from "p-limit";
const limit = pLimit(10);
const results3 = await Promise.all(ids.map(id => limit(() => fetchItem(id))));
// Best of all: one batched call — fetchItems(ids)
```

!!! challenge "Checkpoint: profile a slow endpoint"
    Create an endpoint that does something CPU-heavy (for example sorting 1 million objects or JSON-stringifying a large object), run `node --cpu-prof`, load it, and open the profile in Chrome DevTools. You are ready to continue if you can point to the widest function in the flame graph and show a measurable improvement after changing it.

## Worker threads for CPU-bound work

When CPU work must happen in the service, move it off the main thread with a worker pool (**Piscina**):

```typescript
import Piscina from "piscina";
const pool = new Piscina({ filename: new URL("./resize.worker.js", import.meta.url).href });

app.post("/thumbnail", async (c) => {
  const buf = Buffer.from(await c.req.arrayBuffer());
  const out = await pool.run(buf);           // runs in another thread; event loop stays free
  return c.body(out, 200, { "Content-Type": "image/webp" });
});
```

Better still for heavy, non-interactive work: a background job queue (Book 05).

## Memory: leaks and pressure

### How Node memory works

V8 manages a **heap** with garbage collection. Young objects are collected quickly (scavenges); long-lived objects move to the old generation (collected by slower mark-sweep-compact cycles). Symptoms of trouble: steadily growing heap ("sawtooth" pattern whose minimum keeps rising), long GC pauses, and eventually `JavaScript heap out of memory` crashes or container OOM kills.

### Common leak sources

| Source | Example |
|---|---|
| Unbounded caches | `const cache = new Map()` that only grows |
| Event listeners never removed | Adding a listener per request to a long-lived emitter |
| Closures holding big objects | Timers or callbacks referencing request data |
| Global arrays for "debugging" or metrics | Pushing every request into an array |
| Per-key metric labels with unbounded cardinality | User IDs as metric labels |
| Unclosed resources | Streams, sockets, DB clients not released |

### Finding leaks

1. Watch `process.memoryUsage()` (heapUsed, rss) as a metric over time.
2. Take **heap snapshots**: `node --inspect` → DevTools Memory → snapshot; or `v8.writeHeapSnapshot()`; or `node --heapsnapshot-signal=SIGUSR2`.
3. Take one snapshot, run load for a while, take another; use the **comparison** view to see which object types grew and the **retainers** path showing what keeps them alive.

### Fixes and limits

- Bound every cache (LRU with max size and TTL: `lru-cache`).
- Use `WeakMap`/`WeakRef` for metadata attached to objects you do not own.
- Set the heap limit to fit the container: `--max-old-space-size` (in MB) around 75% of the container memory limit.
- Stream large data instead of buffering it (`pipeline(readable, transform, writable)`).

## Micro-optimizations (last, and only with evidence)

- Prefer fast libraries for hot paths (Fastify's schema-based serialization `fast-json-stringify`, Pino logging, `undici` for HTTP clients with keep-alive).
- Avoid creating huge numbers of short-lived objects in hot loops.
- Cache compiled regexes and templates; precompute constants.
- Keep functions monomorphic in very hot paths (consistent object shapes) — V8 optimizes them better.
- Benchmark with tools like `mitata` or `tinybench`, on realistic data, and verify gains under load.

## What comes next

In most backends the biggest costs are not in application code but in the database. Chapter 3 covers database performance: finding slow queries, reading plans, fixing access patterns, pooling and locks.

!!! summary "Chapter summary"
    - In Node, event loop delay is the key health metric; synchronous work blocks every request.
    - CPU profile under load; read flame graphs by the widest top frames.
    - Most slowness is waiting: trace it; parallelize independent awaits; batch; bound concurrency.
    - Move CPU-heavy work to worker threads or job queues.
    - Find leaks with heap snapshot comparisons; bound caches; set heap limits for containers; stream large data.
    - Micro-optimize only hot paths with benchmarks.

!!! exercise "Exercises"
    1. Add an endpoint that sorts 1M numbers synchronously; measure event loop delay and other endpoints' latency under load; move it to a Piscina worker and compare.
    2. Generate a flame graph of your API under autocannon load with 0x; identify the top three self-time functions.
    3. Create a leak (a Map storing every request), find it with two heap snapshots, and fix it with an LRU.

!!! quiz "Quiz"
    1. Event-loop delay p99 is 180 ms while CPU usage is 35%. What does that suggest, and how do you find the cause?
    2. A flame graph shows 40% of samples in `JSON.parse`. Give two ways to reduce that cost.
    3. Heap usage grows by 50 MB per hour and never drops after GC. What do you compare in heap snapshots to find the leak?
    4. Why does moving a 500 ms computation to a worker thread improve other requests' latency even though the computation still takes 500 ms?
    5. When is a micro-optimisation (for example replacing `map().filter()` with a single loop) justified?
