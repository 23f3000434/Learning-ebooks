# Tail Latency, Overload and Garbage Collection: Measured

## Where we are

Chapters 1–6 gave the theory, tools and tests. This chapter measures, on a real machine, the specific mechanisms behind slow requests and overload: connection setup (Chapter 4), blocking work on the event loop (Chapter 2), a misleading load generator (Chapter 6), overload without admission control (Chapter 1's queueing curve), garbage collection pauses and retry storms (Book 06, Chapter 5).

Ideas this chapter uses:

- **Coordinated omission**: a measurement error where the load generator slows down with the system and stops recording the requests users would have sent.
- **Admission control / load shedding**: rejecting excess requests quickly (for example `503`) instead of queueing them until they time out.
- **Garbage collection pause**: time when the runtime stops (or slows) your code to reclaim unused memory (Book 00, Chapter 2).

## The problem

Average latency is fine, but 1% of requests take 40× longer, and users who load a page that fans out to 20 backend calls hit that 1% most of the time (Book 30, Chapter 3). During a traffic spike, the service does not just slow down a little. Latency jumps from milliseconds to seconds, and the service keeps failing for a while even after the spike ends. These are **tail latency** and **overload** problems. They have specific, measurable causes. This chapter measures them on a real machine with Node.js 25 so that every claim comes with a number you can reproduce.

All measurements below were taken on an Apple-silicon laptop with the client and server as separate Node processes on localhost. Absolute numbers will differ on your hardware. The **ratios and shapes** are what matter.

## First principle: tail latency comes from waiting, not from working — a request is slow because it queued behind something (other requests, a blocked event loop, a GC pause, a lock, a retry), so find the queue and bound it

## Measurement 1: what a connection costs

Every new TCP connection costs a handshake, and every new TLS connection costs one or two more round trips plus cryptography (Book 19). Even on localhost, with no network latency at all, the difference is large:

```javascript
// ka.mjs — 3,000 sequential GET requests to a local Node server
const noKa = await run(new http.Agent({ keepAlive: false }), 3000);
const ka   = await run(new http.Agent({ keepAlive: true, maxSockets: 1 }), 3000);
```

```text
per request, sequential, localhost: new connection 246 µs, keep-alive 46 µs
```

A new connection per request is **5.3× slower** here, before any network distance. Across a data centre (0.5 ms RTT), TCP adds one round trip and TLS 1.3 adds another, so a new connection costs at least 1 ms more. Across regions (100 ms RTT), it costs at least 200 ms more. So:

- reuse connections (HTTP keep-alive agents, database pools, gRPC channels);
- size pools for your concurrency (Little's Law: Chapter 1);
- watch for clients that silently create a new agent or client object per request, which is a common bug in code that constructs an SDK client inside the request handler.

## Measurement 2: one slow route slows every route

Node runs JavaScript on one thread (Chapter 2). This experiment has a server with two routes:

```javascript
// server.mjs
function busy(ms) { const end = performance.now() + ms; while (performance.now() < end) {} }
http.createServer((req, res) => {
  if (req.url === "/slow") busy(50);    // 50 ms of synchronous CPU work, e.g. a big JSON.parse or a sync crypto call
  res.end("ok");
}).listen(18081);
```

A separate load-generator process sends `/fast` at a **fixed rate** of 200 requests per second for 5 seconds. Each latency is measured from the moment the request was **scheduled**, which matters (see Measurement 3). It also sends `/slow` at 0, 2 or 10 requests per second.

```text
/slow rate   /fast p50   /fast p90   /fast p99   /fast max   server event-loop delay max
0/s          0.18 ms     0.35 ms     0.64 ms     1.2 ms      12 ms*
2/s          0.18 ms     0.70 ms     45.06 ms    46.3 ms     60 ms
10/s         0.24 ms     38.78 ms    46.29 ms    61.4 ms     60 ms
                                         * floor set by the 10 ms sampling resolution of the histogram
```

Two `/slow` requests per second, which is **1% of traffic**, raised the p99 of the **other** route by **70×**, from 0.64 ms to 45 ms. At 10 per second, the p90 is 39 ms. The median barely moved. A dashboard showing average or median latency would show nothing wrong.

The arithmetic explains it. Ten 50 ms blocks per second keep the event loop blocked 500 ms out of every 1,000 ms. Any `/fast` request arriving during a block waits for the rest of it, between 0 and 50 ms, 25 ms on average. Since half the time is blocked, about half the requests wait, and that matches p90 ≈ 39 ms.

Fixes, in order of preference:

1. **Remove the synchronous work.** Use streaming JSON parsing, async crypto, or paginate instead of processing everything at once.
2. **Move it to a worker thread** or to a separate service, so that the event loop only waits for a message (Chapter 2).
3. **Isolate it**: give expensive routes their own process pool, so they cannot delay cheap ones. This is the bulkhead pattern (Book 06).
4. **Alert on event-loop delay**, which showed the problem directly: a 60 ms max against a healthy floor.

The same pattern appears in every runtime with shared resources: a full GC in the JVM (Book 26), a long transaction holding a lock in PostgreSQL (Book 21), a slow query occupying every connection in a pool. One slow class of work inflates the tail of everything that shares its queue.

## Measurement 3: the load generator can lie (coordinated omission)

Now repeat the 10-per-second `/slow` experiment with a **closed-loop** client: one client that sends a `/fast` request, waits for the response, then immediately sends the next. Many simple benchmark scripts work exactly this way.

```text
closed loop, /slow 10/s:  /fast n=71,029  p50 0.04 ms  p90 0.05 ms  p99 0.08 ms  max 50.7 ms
open loop,   /slow 10/s:  /fast n=1,000   p50 0.24 ms  p90 38.78 ms p99 46.29 ms max 61.4 ms
```

The closed-loop run reports a p99 of **0.08 ms**, which suggests a perfectly healthy service. It is the same server under the same `/slow` load. The closed-loop client was **stalled along with the server**. During each 50 ms block it had one request outstanding and sent nothing else, so it recorded **one** slow sample per block instead of the roughly 10 requests that real users, arriving independently every 5 ms, would have experienced. The 33 slow samples are lost among 71,000 fast ones. This is **coordinated omission**, a term coined by Gil Tene: the measuring system coordinates with the system under test and omits exactly the samples that matter.

Rules for load testing (Chapter 6):

- Use **open-loop, constant-arrival-rate** generators. Examples are k6's `constant-arrival-rate` executor, wrk2, Vegeta and Gatling's open injection profiles.
- Measure latency from the **intended** send time, not from when the client got around to sending.
- Distrust any result where requests per second rose during a stall, or where the maximum is huge but p99 is tiny.

!!! challenge "Checkpoint: reproduce coordinated omission"
    Run the server from Measurement 2 and measure `/fast` with both an open-loop and a closed-loop client while `/slow` runs 10 times per second. You are ready to continue if your closed-loop p99 is far lower than your open-loop p99 and you can explain which one users would experience.

## Measurement 4: overload without a limit is a cliff

The next server does 2 ms of CPU work and 3 ms of asynchronous waiting per request. One Node process can therefore serve at most about 500 requests per second, the CPU-bound limit (1 / 2 ms). An open-loop client offers 300 per second, then 600 per second, for 6 seconds each.

```javascript
// shed-server.mjs
const LIMIT = Number(process.argv[2]) || Infinity;   // max requests admitted at once
let inflight = 0;
http.createServer((req, res) => {
  if (inflight >= LIMIT) {                // admission control: fail fast instead of queueing
    res.statusCode = 503; res.setHeader("retry-after", "1"); res.end("busy"); return;
  }
  inflight++;
  busy(2);                                 // 2 ms CPU
  setTimeout(() => { inflight--; res.end("ok"); }, 3);   // 3 ms async I/O
}).listen(18082);
```

```text
                     offered   succeeded      goodput   success p50   success p99   rejected (503)
no limit             300/s     1800/1800      300/s     6 ms          14 ms         0
no limit             600/s     3600/3600      434/s     136 ms        5,283 ms      0     (took 8.3 s to finish 6 s of load)
in-flight limit 20   300/s     1800/1800      300/s     5 ms          7 ms          0
in-flight limit 20   600/s     2977/3600      493/s     59 ms         84 ms         623   (503 p50 40 ms)
```

Without a limit, at 600 per second (120% of capacity):

- every request was eventually served, but the p99 was **5.3 seconds**;
- the queue kept growing for the whole test and took 2.3 seconds to drain after the load stopped;
- goodput fell to **434 per second**, below capacity, because the server also spent CPU accepting and holding thousands of waiting connections.

In production, clients time out long before 5 seconds, typically at 1–3 s. So most of those "successful" responses arrive after the client has given up. The server does all the work and the user gets an error anyway. Worse, the clients retry (Measurement 6).

With a limit of 20 requests in flight:

- the server served **493 per second** (near capacity) with a p99 of **84 ms**;
- it rejected the excess 17% quickly with `503 Retry-After: 1`, which the client or load balancer can retry elsewhere or later.

Even the rejections took 40 ms at the median. That is because the server had to read each request from a busy event loop before rejecting it. In production, shed load **as early as possible**, at the load balancer, the API gateway or the accept queue, before parsing and authentication.

How to choose the limit: by Little's Law, concurrency = throughput × latency. 500 per second × 5 ms = 2.5 requests in flight on average at full utilisation. A limit of 20 allows bursts while keeping the worst-case queueing delay near 20 × 2 ms = 40 ms of CPU. Libraries such as Netflix's `concurrency-limits` and Envoy's adaptive concurrency filter **adjust the limit automatically** by watching latency, in the style of TCP congestion control (Book 19, Chapter 4). This works better than a hand-picked constant.

## Measurement 5: garbage collection pauses grow with the live heap

V8 (Book 25, Chapter 7) has two main collections:

- **Minor GC (scavenge)** copies live objects out of the small young generation.
- **Major GC (mark-compact)** traces the whole heap. Much of the marking happens incrementally and concurrently, but it ends with a stop-the-world phase.

This program retains a cache of long-lived objects, either about 20 MB or about 400 MB. It then runs 300,000 iterations of request-like work: it allocates short-lived arrays and replaces a cache entry every 10 iterations. GC events are recorded with `PerformanceObserver({ entryTypes: ["gc"] })` during the work phase only.

```text
retained heap ~20 MB (67,552 objects), work 357 ms
  minor (scavenge)       count 36  total   9.9 ms  median 0.19 ms  max   0.86 ms
  major (mark-compact)   count  1  total   2.4 ms  median 2.38 ms  max   2.38 ms

retained heap ~400 MB (2,097,153 objects), work 590 ms
  minor (scavenge)       count 17  total  68.5 ms  median 2.11 ms  max  11.89 ms
  major (mark-compact)   count  3  total 157.9 ms  median 27.29 ms max 125.00 ms
```

The work was identical. With a 400 MB live heap:

- minor GC pauses were about **11× longer** at the median. Cache writes create pointers from old objects to young ones, and the scavenger must scan those old-to-new references (the remembered set) on every collection;
- major GC pauses reached **125 ms**, and the run took 65% longer in total.

A 125 ms pause stops every request in the process, as the blocked event loop did in Measurement 2.

Practical consequences:

- **Large in-process caches have a GC cost.** Above a few hundred megabytes, move the cache out of the heap: to Redis, to `Buffer`/`ArrayBuffer`-based storage that V8 does not trace object by object, or to a separate process.
- **Measure GC in production.** Export GC pause durations (`PerformanceObserver` gc entries, or `--trace-gc` while debugging) and correlate them with latency spikes.
- **Set `--max-old-space-size`** to match the container's memory limit, leaving headroom for off-heap memory, at roughly 75% of the limit. Otherwise V8 may grow past the cgroup limit and be OOM-killed (exit code 137, Book 08).
- **Reduce allocation in hot paths**: reuse buffers, avoid building intermediate arrays, stream instead of materialising large results. Less allocation means fewer scavenges.
- The same principles apply to the JVM, whose collectors (G1, ZGC, Shenandoah) trade throughput for pause time (Book 26, Chapter 4), and to Go and .NET.

## Measurement 6 (by arithmetic): retries multiply load

Suppose a three-tier call chain, where every tier retries failed calls up to 3 times (4 attempts in total). If the bottom service is overloaded and fails every call:

```text
attempts at the bottom tier per user request = 4 × 4 × 4 = 64
```

A service that was failing because of too much load now receives **64 times** the load. This is a **retry storm**, and it is the reason outages often get worse after the original trigger is gone. Defences:

| Defence | How it works |
|---|---|
| Retry at one layer only | Usually the outermost client or the edge; inner layers fail fast |
| Retry budgets | Allow retries only while retries are < 10% of requests (gRPC retry throttling, Envoy retry budgets, Finagle) |
| Exponential backoff with jitter | `sleep = random(0, min(cap, base × 2^attempt))` spreads retries in time (AWS "full jitter") |
| Circuit breakers | After a failure threshold, stop calling for a cool-down period and fail immediately (Book 06) |
| Retry only retryable errors | Timeouts, 503, 429 with `Retry-After`; never 400/401/404; only idempotent operations or with idempotency keys |
| Deadlines, not per-hop timeouts | Propagate the remaining time budget (gRPC deadlines, a `x-request-deadline` header); a tier with 50 ms left should not start a 200 ms call |

**Timeout budgeting.** Take a user-facing endpoint with a 1,000 ms target that calls service B, which calls service C:

```text
edge timeout 1000 ms
  └─ A: own work ~50 ms, calls B with timeout 800 ms (retries only if enough of the 1000 ms budget remains)
       └─ B: own work ~50 ms, calls C with timeout min(600 ms, remaining deadline − 50 ms)
            └─ C: must answer or give up within its deadline; checks remaining time before expensive work
```

Inner timeouts must be **shorter** than outer ones. If C's timeout is longer than B's, B gives up while C keeps working on a request nobody is waiting for. Set each timeout from the dependency's measured latency, a little above its p99.9, and not from round numbers.

## Measurement 7 (by arithmetic): hedged requests cut the tail

When a request is idempotent and the latency tail comes from random stalls such as GC, noisy neighbours or a slow disk, send a **second copy** to another replica if the first has not answered by the p95 latency, and use whichever answers first. This is the **hedged request** from Dean and Barroso's *The Tail at Scale*:

- Suppose each replica independently exceeds 100 ms with probability 5%. Then both copies exceed it with probability 0.05 × 0.05 = 0.25%. The tail beyond p95 shrinks by about 20×.
- The extra load is only about 5%, because the hedge is sent only for the slowest 5% of requests.

Use hedging for reads against replicated stores and caches. Cancel the losing request. Do not hedge non-idempotent writes, and do not hedge when the slowness is caused by overload, because hedging adds load.

## Putting it together: a tail-latency checklist

1. Measure correctly: open-loop load, intended-start timing, histograms (p50/p99/p999/max), not averages (Measurement 3).
2. Find what requests wait behind:
   - event-loop delay and GC pauses (Node, Measurements 2 and 5);
   - connection-pool wait time and lock waits (database, Chapter 3);
   - CPU throttling (container limits, Book 32, Chapter 1).
3. Reuse connections and size pools with Little's Law (Measurement 1).
4. Isolate expensive work: workers, separate pools, bulkheads.
5. Bound every queue. Admission control and load shedding return 503 early, and adaptive concurrency limits keep goodput near capacity (Measurement 4).
6. Keep live heaps small, or off-heap. Monitor GC.
7. Use one retry layer with budgets, jittered backoff and circuit breakers. Propagate deadlines, with inner timeouts shorter than outer ones (Measurement 6).
8. Hedge idempotent reads when the tail comes from random stalls (Measurement 7).

## What comes next

Book 07 is complete: you can measure and improve backend performance, from code to queues to overload. The next step is running these systems in production: servers, containers, CI/CD, cloud infrastructure and Kubernetes. Book 08 covers deployment and DevOps.

!!! summary "Chapter summary"
    - Tail latency comes from waiting in queues; bound the queues and you bound the tail.
    - Connection reuse made requests 5.3× cheaper even on localhost; across networks the saving is one or more round trips per request.
    - One synchronous 50 ms route at 1% of traffic raised another route's p99 70× (0.64 → 45 ms) while the median did not move; isolate or offload blocking work and alert on event-loop delay.
    - Closed-loop load generators hide stalls (p99 0.08 ms vs 46 ms for the same server): use open-loop, constant-arrival-rate tools and intended-start timing.
    - Without admission control, 120% load produced 5.3 s p99 and lower goodput; an in-flight limit of 20 kept p99 at 84 ms and goodput at 493/s by rejecting 17% quickly — shed early and prefer adaptive limits.
    - GC pauses scale with the live heap (major pause max 2.4 ms at 20 MB vs 125 ms at 400 MB); keep large caches off-heap, size the heap to the container, reduce allocation, and monitor GC.
    - Retries multiply load (4 × 4 × 4 = 64×); retry at one layer with budgets, jittered backoff, circuit breakers and deadline propagation; hedge idempotent reads to cut random-stall tails.

!!! summary "Book 07 summary"
    You understand latency, throughput, percentiles, Little's Law and queueing; you can profile Node.js CPU, event loop and memory; optimize database queries, indexes, access patterns, pools and locks; improve I/O with connection reuse, batching, streaming and multi-level caching; build observability with logs, metrics, traces and SLO alerts; run realistic open-loop load tests to plan capacity and cost; and control tail latency and overload with isolation, admission control, GC awareness, disciplined retries, deadlines and hedging — each backed by measurements you can reproduce. Next: **Book 08 — Deployment and DevOps.**

!!! exercise "Exercises"
    1. Reproduce Measurement 2 with your own service: add a route that blocks for 50 ms, drive the rest of the service with k6's `constant-arrival-rate`, and compare p50, p99 and event-loop delay.
    2. Run the same test with a closed-loop tool (e.g. a simple `for` loop or default `autocannon`) and with an open-loop one; explain the difference in reported p99.
    3. Add an adaptive concurrency limit (or a fixed in-flight limit computed with Little's Law) to a service and load-test it at 80%, 100% and 150% of capacity; plot goodput and p99.
    4. Record GC pauses in a Node service with `PerformanceObserver` and export them as a histogram metric; find the heap size at which major pauses exceed your latency SLO.
    5. Draw your production call graph, write down each hop's timeout and retry policy, and compute the worst-case retry amplification; then fix the policy so inner timeouts are shorter than outer ones and only one layer retries.

!!! quiz "Quiz"
    1. A service runs at 600 requests per second with p99 = 40 ms. A 50 ms synchronous task now runs 5 times per second. Estimate the fraction of requests that wait behind it and the new worst-case wait.
    2. In Measurement 4, why did goodput drop to 434 per second without a limit, below the server's capacity of about 500?
    3. A service has a 1 s client timeout, and at 120% load its queueing delay reaches 5 s. What fraction of the work it does is wasted?
    4. Using Little's Law, choose an in-flight limit for a service with capacity 2,000 requests per second and a 10 ms service time, allowing up to 50 ms of queueing.
    5. A replica occasionally pauses for 120 ms in GC. Explain how hedged requests at the p95 latency reduce the impact, and when you must not hedge.
