# Performance Fundamentals: Latency, Throughput and Queues

## Where we are

Book 06 designed systems that scale out across many machines. Scaling out multiplies cost, so before adding machines you should make each one efficient and know exactly where time goes. This book is about backend performance: the laws that relate latency, throughput and load, how to profile, how to fix databases, I/O and caching, how to observe production, how to load test, and why the slowest requests behave the way they do.

How this book is built:

- Chapter 1: the theory every later chapter uses (percentiles, Little's Law, queueing, Amdahl's Law).
- Chapters 2–4: finding and fixing costs in code, databases and I/O.
- Chapter 5: observability in production.
- Chapter 6: load testing and capacity planning.
- Chapter 7: tail latency, overload and GC, measured.

Ideas this chapter uses:

- **Throughput and latency**: requests completed per second, and time taken by one request.
- **Utilisation**: the fraction of time a resource (CPU, disk, a connection) is busy; 100% means no spare capacity.
- **Percentiles**: p50, p95, p99 describe the distribution of latencies; averages hide slow requests (Book 04, Chapter 2).

## The problem

"The API is slow" can mean many things: every request is slow, some requests are very slow, it is fast at night but slow at noon, or it falls over during a sale. Each has a different cause and fix. To optimize backends you need precise vocabulary and a few laws that explain how systems behave under load.

## First principle: work, waiting and capacity

Every request's time is **work** (CPU, disk, network actually being used) plus **waiting** (in queues: for a CPU, a database connection, a lock, a slow dependency). Under light load, latency is mostly work. As load approaches capacity, **waiting explodes**. Most real performance problems are waiting problems.

## Key metrics

| Metric | Meaning |
|---|---|
| **Latency** (response time) | Time for one request, from the client's view (includes waiting) |
| **Throughput** | Requests (or jobs, bytes) completed per second |
| **Concurrency** | Requests in progress at the same time |
| **Utilization** | Fraction of time a resource is busy (CPU 70%) |
| **Saturation** | Work waiting because the resource is full (run queue length, pool wait queue) |
| **Error rate** | Fraction of failed requests |

### Percentiles, not averages

Latencies are not normally distributed; they have long tails. An average of 80 ms can hide that 1% of users wait 3 seconds.

- **p50** (median): typical experience.
- **p95 / p99**: the slow tail — often your most valuable users (big carts, many items, power users).
- **p99.9 / max**: outliers; important at scale.

**Tail amplification**: if a page calls 20 backend services in parallel and each has a 1% chance of being slow, the page is slow ~18% of the time (1 − 0.99²⁰). Fan-out makes tails matter enormously.

!!! warning "Never average percentiles"
    The average of p99s from 10 servers is not the p99 of the whole system. Aggregate raw data or histograms (Prometheus histograms, HDR histograms), then compute percentiles.

## Little's Law

For any stable system:

```text
L = λ × W
concurrency (requests in system) = throughput (requests/second) × latency (seconds)
```

Uses:

- An API at 2,000 req/s with 50 ms latency has 2,000 × 0.05 = **100 requests in flight** on average. If each holds a DB connection the whole time, you need ~100 connections (plus headroom) — or connections must be held for less time.
- If latency jumps to 500 ms because the DB slowed, concurrency jumps to 1,000 — exhausting pools, memory and sockets. Slowness causes overload.
- Worker sizing: a queue receiving 300 jobs/s, each taking 200 ms → 60 concurrent workers needed (at 100% utilization; plan more).

## Queueing: why latency explodes near capacity

For a simple queue, waiting time grows roughly like `utilization / (1 − utilization)`:

| Utilization | Relative waiting time |
|---|---|
| 50% | 1× |
| 70% | 2.3× |
| 80% | 4× |
| 90% | 9× |
| 95% | 19× |
| 99% | 99× |

**Lesson:** do not plan to run resources near 100%. Keep CPU-bound services around 50–70% at peak for headroom; latency-sensitive systems lower. Variability (bursty arrivals, uneven request sizes) makes queues worse — reducing variability (smoothing bursts, separating big and small requests) helps as much as adding capacity.

!!! challenge "Checkpoint: apply the queueing curve"
    A server handles one request in 10 ms of service time. Using the simple single-server queue formula (response time = service time ÷ (1 − utilisation)), compute response times at 50%, 80%, 90% and 95% utilisation. You are ready to continue if you can explain why capacity planning targets 60–70% utilisation rather than 95%.

## Amdahl's Law and the bottleneck

Speeding up one part only helps as much as that part's share of the total. If the database takes 80% of request time, making your JSON serialization twice as fast gains almost nothing. **Find the bottleneck first.** A system's throughput is limited by its **most constrained resource** — improving anything else does not increase throughput.

## Two methods to analyze any system

### USE method (for resources)

For every resource (CPU, memory, disk, network, connection pools, thread pools, locks), check:

- **U**tilization — how busy?
- **S**aturation — how much queued work?
- **E**rrors — any failures?

### RED method (for services)

For every service/endpoint:

- **R**ate — requests per second
- **E**rrors — failed requests per second
- **D**uration — latency distribution (percentiles)

RED tells you **that** users are suffering; USE tells you **which resource** is responsible.

## Where backend time typically goes

| Cause | Typical symptom |
|---|---|
| Slow database queries (missing index, bad plan, too much data) | p99 latency high on specific endpoints; DB CPU/IO high |
| Too many queries (N+1) | Latency grows with result size; many small DB queries per request |
| Waiting for connections (pool exhausted) | Latency spikes under load while DB itself is fine |
| Slow external APIs | Latency follows third-party performance; threads/sockets pile up |
| CPU-heavy work on the request path (JSON of huge payloads, crypto, templating, regex) | High CPU; event loop lag in Node |
| Lock contention (DB row locks, mutexes) | Throughput plateaus; latency rises with concurrency |
| Garbage collection pauses / memory pressure | Periodic latency spikes; growing memory |
| Network: chatty calls, big payloads, cross-region hops | High latency even with low CPU |
| Cold starts (serverless, JIT warm-up, empty caches) | Slow first requests after deploy/scale-up |

## The optimization process

1. **Define the goal** in user terms: "p99 of `GET /feed` < 300 ms at 5,000 req/s."
2. **Measure** the current state in production (metrics, traces) and reproduce under load.
3. **Find the bottleneck** with data (traces show where time goes; profilers show what CPU does).
4. **Form a hypothesis** and change **one thing**.
5. **Measure again** under the same conditions.
6. **Keep or revert**; add a regression check (benchmark, load test, alert).

!!! tip "The cheapest optimizations come first"
    In order of typical payoff per effort: add/fix an index → remove N+1 queries → cache a hot read → do work in parallel instead of sequentially → move work off the request path (queue) → reduce payload size → tune pools and timeouts → then micro-optimize code → then rewrite in another language (rarely needed).

## What comes next

The fundamentals tell you that time is spent working or waiting, but not where in your code. Chapter 2 covers profiling Node.js: CPU profiles and flame graphs, event-loop delay, asynchronous waits and memory.

!!! summary "Chapter summary"
    - Latency = work + waiting; waiting dominates near capacity.
    - Use percentiles (p50/p95/p99), aggregated correctly; fan-out amplifies tails.
    - Little's Law: concurrency = throughput × latency — slowdowns cause overload.
    - Queueing delay explodes as utilization approaches 100%; keep headroom; reduce variability.
    - Find the bottleneck (Amdahl). Use USE for resources and RED for services.
    - Optimize with a measured, one-change-at-a-time loop.

!!! exercise "Exercises"
    1. A service handles 800 req/s at p50 40 ms and p99 400 ms. Using Little's Law, estimate average concurrency. How many DB connections if each request holds one for its whole duration?
    2. Compute the probability that a page making 50 parallel calls hits at least one call above that service's p99.
    3. Build RED dashboards (even in a spreadsheet from logs) for your Book 05 API.

!!! quiz "Quiz"
    1. An API serves 2,000 requests per second with an average latency of 150 ms. How many requests are in progress on average? If each one holds a database connection for 40 ms, how many connections are busy on average?
    2. 90% of a batch job can run in parallel. What is the maximum speedup with 8 cores, and with unlimited cores?
    3. Average latency is 80 ms, but p99 is 2.4 s. Give two reasons the average misleads.
    4. Apply the USE method to a database server: list one utilisation, saturation and error metric each.
    5. Why can doubling the CPU speed of a service that is 90% I/O wait reduce its latency by only about 5%?
