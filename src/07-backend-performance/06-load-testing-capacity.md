# Load Testing and Capacity Planning

## Where we are

Chapter 5 showed how to observe production. This chapter tests the system before production finds its limits: load, stress, spike and soak tests, realistic scenarios, reading results, capacity planning with headroom, and performance tests in CI. The theory from Chapter 1 (queues and utilisation) explains every curve you will see.

Ideas this chapter uses:

- **Open vs closed workload model**: an open model sends requests at a fixed arrival rate regardless of responses; a closed model waits for each response before sending the next (Chapter 7 shows why this matters).
- **Headroom**: spare capacity kept for spikes and failures; for example running at most 60–70% of measured capacity.
- **Soak test**: a long test at moderate load, to find leaks and slow degradation.

## The problem

Your service works with ten testers. Will it work with 10,000 users on sale day? The only reliable way to know **before** customers find out is to simulate load and observe. And to plan infrastructure (and costs), you need to know how much load one instance can handle.

## First principle: find the limits in a safe place, then plan with headroom

Load testing answers: at what load does latency exceed the SLO? What breaks first? Does the system recover after the spike? Capacity planning turns those answers into "how many instances/what database size for expected peak plus margin".

## Types of load tests

| Test | Shape | Question |
|---|---|---|
| **Smoke** | Tiny load, short | Does the test script work? |
| **Load** | Expected peak traffic for 15–60 min | Do we meet SLOs at normal peak? |
| **Stress** | Increase until failure | Where is the breaking point, and what breaks first? |
| **Spike** | Sudden jump (e.g., 10× in 1 minute) | Do we survive flash crowds; does autoscaling react in time? |
| **Soak (endurance)** | Normal load for hours | Memory leaks, connection leaks, slow degradation, log/disk growth |
| **Breakpoint** | Slowly ramp up forever | Maximum sustainable throughput |

## Tools

| Tool | Notes |
|---|---|
| **k6** (Grafana) | Scripts in JavaScript, great CLI, thresholds, cloud/distributed options |
| **Artillery** | YAML/JS scenarios, good for HTTP, WebSocket, Socket.IO |
| **Gatling** | Scala/Java/Kotlin DSL, detailed reports |
| **Locust** | Python scenarios |
| **autocannon / wrk / oha** | Quick single-endpoint HTTP benchmarks |

### A k6 scenario

```javascript
// checkout-load.js — run: k6 run checkout-load.js
import http from "k6/http";
import { check, sleep } from "k6";

export const options = {
  scenarios: {
    browse_and_buy: {
      executor: "ramping-arrival-rate",           // open model: fixed arrival rate (realistic)
      startRate: 50, timeUnit: "1s",
      preAllocatedVUs: 200, maxVUs: 2000,
      stages: [
        { target: 200, duration: "5m" },          // ramp to 200 iterations/s
        { target: 200, duration: "20m" },         // hold at expected peak
        { target: 600, duration: "2m" },          // spike
        { target: 0, duration: "3m" },            // recovery
      ],
    },
  },
  thresholds: {
    "http_req_failed": ["rate<0.01"],
    "http_req_duration{name:product}": ["p(95)<250", "p(99)<500"],
    "http_req_duration{name:checkout}": ["p(99)<1500"],
  },
};

const BASE = __ENV.BASE_URL;

export default function () {
  const list = http.get(`${BASE}/api/products?limit=20`, { tags: { name: "list" } });
  check(list, { "list 200": (r) => r.status === 200 });
  const products = list.json("items");
  const p = products[Math.floor(Math.random() * products.length)];

  http.get(`${BASE}/api/products/${p.id}`, { tags: { name: "product" } });
  sleep(Math.random() * 3);                       // think time

  if (Math.random() < 0.05) {                     // 5% of visitors buy
    const res = http.post(`${BASE}/api/checkout`,
      JSON.stringify({ items: [{ productId: p.id, qty: 1 }] }),
      { headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
        tags: { name: "checkout" } });
    check(res, { "checkout ok": (r) => r.status === 201 || r.status === 409 });
  }
}
```

!!! challenge "Checkpoint: find a knee"
    Run a k6 test with the `ramping-arrival-rate` executor against a local service, increasing requests per second in steps. Plot throughput and p95 latency against offered load. You are ready to continue if you can point to the "knee" where latency rises sharply and state the maximum sustainable rate with your SLO.

## Making load tests realistic

- **Traffic mix**: model real proportions of endpoints from production analytics (e.g., 70% browse, 20% search, 5% cart, 5% checkout).
- **Open vs closed models**: real users arrive regardless of how slow you are (open model, `arrival-rate` executors). Closed models (fixed number of virtual users waiting for responses) hide overload because slower responses automatically reduce load — the "coordinated omission" problem.
- **Realistic data**: production-like data volumes (a table with 1,000 rows behaves nothing like one with 50M), realistic distributions (hot products, power users), unique users/sessions so caches are not unrealistically warm.
- **Environment**: a production-like environment (same instance types, DB size, configs), or carefully controlled tests in production with synthetic accounts and feature flags.
- **Dependencies**: third-party APIs (payments, SMS) must be stubbed or use sandbox modes — never load-test someone else's production without permission.
- **Load generator capacity**: make sure the generator itself is not the bottleneck (CPU, network); distribute it if needed.

## Running and reading a test

During the test, watch your dashboards, not just the tool's summary:

- **Latency percentiles vs throughput**: the curve stays flat, then bends upward sharply — the knee is your practical capacity.
- **Errors**: what kind? Timeouts, 503s from load shedding, DB connection errors, 429s?
- **Saturation signals**: CPU, event loop delay, DB pool wait, DB CPU/IO, locks, queue lag, GC.
- **First bottleneck**: the resource that saturates first. Fix or scale it, then repeat — the next bottleneck appears.
- **Recovery**: after the spike, does latency return to normal, or does the system stay degraded (metastable failure)?
- **Autoscaling behavior**: how long until new instances serve traffic? Do they overwhelm the DB with connections?

## Capacity planning

1. **Forecast demand**: peak requests/second (from historical growth, marketing plans, seasonal events) × a safety factor.
2. **Measure per-unit capacity**: from load tests, the maximum throughput per instance at which SLOs still hold (e.g., 600 req/s per 1-vCPU pod at p99 < 300 ms).
3. **Compute**: required instances = peak RPS / (capacity per instance × target utilization). Example: 12,000 req/s / (600 × 0.6) ≈ 34 pods. Plus **N+1/N+2 redundancy** for zone failures (if one of three zones fails, the remaining two must carry the load → plan for 1.5×).
4. **Check shared dependencies**: the database, caches, queues and third-party limits scale differently from stateless pods — they are usually the real ceiling.
5. **Plan lead times**: database upgrades, quota increases, reserved capacity purchases take time.
6. **Revisit** regularly and after major features.

### Cost as a performance metric

Performance work reduces cost: fewer instances, smaller databases, less egress. Track **cost per request** or **cost per active user**. Right-size instances (do not run at 10% CPU), use autoscaling with sensible minimums, use spot/preemptible instances for fault-tolerant workers, and cache to reduce expensive calls (including AI model calls, Book 10).

## Performance testing in CI

- **Microbenchmarks** for hot functions with regression thresholds.
- **Smoke load tests** on every merge to staging (small, fast) with thresholds.
- **Scheduled full load tests** (nightly/weekly) and before big events.
- Store results to compare trends over releases.

## Case study: preparing for a sale event

**Goal:** survive 8× normal traffic for a 2-hour flash sale with checkout p99 < 1.5 s.

| Step | Finding | Action |
|---|---|---|
| Baseline load test at 1× | All SLOs met; DB CPU 35% | — |
| Stress to 8× | At 4×: product API p99 jumps; DB CPU 95%; pool waits | Cache product details in Redis with SWR; add read replica for listing queries |
| Retest to 8× | At 6×: checkout errors from row lock contention on the hot product's stock row | Reserve stock in Redis with atomic Lua decrement as a gate, confirm in DB asynchronously with idempotent order processing; queue checkout bursts |
| Spike test | Autoscaling took 4 minutes; new pods opened 400 DB connections | Pre-scale before the sale; PgBouncer; minimum replica count raised |
| Soak at 3× for 6 hours | Memory growth in worker (unbounded cache) | LRU with max size |
| Final rehearsal | 8× sustained, checkout p99 1.1 s | Added a load-shedding rule for recommendations and a virtual waiting room as last resort |

The next chapter measures the failure modes this case study ran into (blocking work, queueing under overload, retries, GC) one at a time, with reproducible experiments.


## What comes next

Load tests reveal limits; the last chapter measures what happens at and beyond them. Chapter 7 shows, with reproducible experiments, how blocking work, the load generator itself, overload, garbage collection and retries create tail latency, and how to control each.

!!! quiz "Quiz"
    1. A load test reaches 1,200 requests per second at p95 = 180 ms, but at 1,400 the p95 is 2 s and errors appear. With a 70% headroom rule, what capacity do you plan per instance?
    2. Why must load tests use realistic data (for example many distinct users and products) rather than the same request repeated?
    3. A spike test shows errors for 3 minutes while autoscaling adds instances. Name two fixes.
    4. What kind of bug does a 6-hour soak test find that a 10-minute test misses?
    5. Why is a performance test in CI usually a comparison against a baseline rather than an absolute threshold?
