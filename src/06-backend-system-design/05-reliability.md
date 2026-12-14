# Reliability: Designing Systems That Survive Failure

## Where we are

Chapters 2–4 scaled the system across many machines and services. More parts means more failures: a dependency gets slow, a zone loses power, a deploy is bad, traffic spikes. This chapter covers designing for failure: measuring reliability with SLOs, timeouts, safe retries, circuit breakers, graceful degradation, bulkheads, load shedding, redundancy and safe deployments. Book 07, Chapter 7 measures several of these, and Book 32 goes deeper into SRE.

Ideas this chapter uses:

- **Percentile latency**: p99 is the latency that 99% of requests are faster than; the slowest requests determine users' worst experiences (Book 04, Chapter 2).
- **Retry storm**: retries multiplying load on a service that is already failing.
- **Availability**: the fraction of time (or requests) a service works; 99.9% allows about 43 minutes of downtime per 30 days.

## The problem

At scale, something is always broken: a disk fails, a network link drops packets, a dependency gets slow, a deploy has a bug, a whole data center loses power. With 1,000 servers, a server failing every day is normal. Reliable systems are not systems where nothing fails — they are systems that **keep working when parts fail**.

## First principle: assume failure, contain it, recover automatically

1. **Assume** every network call can fail, be slow, or succeed without you knowing.
2. **Contain** failures so one broken part does not take down everything (bulkheads, timeouts, circuit breakers).
3. **Recover** automatically (retries, failover, self-healing orchestration) and **degrade gracefully** when recovery is impossible.

## Measuring reliability: SLIs, SLOs, SLAs and error budgets

| Term | Meaning | Example |
|---|---|---|
| **SLI** (indicator) | A measured number about user experience | % of checkout requests that succeed in < 500 ms |
| **SLO** (objective) | The target for an SLI over a window | 99.9% over 30 days |
| **SLA** (agreement) | A contract with customers, with penalties | 99.5% monthly or service credits |
| **Error budget** | 100% − SLO: how much unreliability is allowed | 0.1% of requests ≈ 43 minutes/month |

**Availability "nines"**:

| Availability | Downtime per month | Per year |
|---|---|---|
| 99% | ~7.3 hours | ~3.65 days |
| 99.9% | ~43.8 minutes | ~8.8 hours |
| 99.95% | ~21.9 minutes | ~4.4 hours |
| 99.99% | ~4.4 minutes | ~52.6 minutes |
| 99.999% | ~26 seconds | ~5.3 minutes |

Each extra nine costs roughly 10× more effort. Choose SLOs per journey based on what users need (checkout: high; weekly report export: lower). The **error budget** turns reliability into a decision tool: budget left → ship features faster; budget burned → focus on reliability.

**Serial dependencies multiply**: if a request needs 5 services each 99.9% available, the chain is ~99.5% available. Reduce hard dependencies on the critical path.

## Timeouts: the most important reliability setting

Without timeouts, a slow dependency makes your threads/connections wait forever; they pile up until your service also stops responding — the failure spreads upward (**cascading failure**).

- Set a timeout on **every** network call (HTTP clients, database queries, Redis, queues).
- Base it on the dependency's observed latency (e.g., p99.9 + margin), not on a guess like 30 seconds.
- Use **deadline propagation**: if the user's request has 2 seconds total, downstream calls get the **remaining** time, not a fresh 2 seconds each.

```typescript
const res = await fetch(url, { signal: AbortSignal.timeout(800) });   // never wait more than 800 ms
```

## Retries, done safely

Retries fix transient failures (a dropped packet, a server restarting) but can **amplify** outages: if every layer retries 3 times, a request through 3 layers can become 27 calls to a struggling database.

Rules:

1. Retry only **idempotent** operations (or those protected by idempotency keys).
2. Retry only **transient** errors (timeouts, 502/503/504, connection resets) — not 400/401/403/404.
3. **Exponential backoff with jitter** (randomized delays) so clients do not retry in sync.
4. **Limit attempts** (2–3) and retry at **one layer** only (usually the closest to the failure, or the edge).
5. **Retry budgets**: allow retries only up to e.g. 10% of normal traffic; beyond that, fail fast.
6. Respect `Retry-After` headers.

## Circuit breakers

If a dependency is clearly down, retrying every request wastes resources and delays the failure. A **circuit breaker** watches failures and "opens" to fail fast:

```text
        failures exceed threshold
CLOSED ───────────────────────────► OPEN  (fail immediately, use fallback)
  ▲                                   │ after cooldown
  │ trial requests succeed            ▼
  └─────────────────────────────── HALF-OPEN (let a few requests through)
                 trial fails → back to OPEN
```

Libraries: `opossum` (Node), resilience4j (Java), Polly (.NET); service meshes provide this at the network level (outlier detection).

!!! challenge "Checkpoint: set timeouts for a call chain"
    For a request path edge → API → recommendation service → database with an end-to-end target of 1 second, set a timeout and retry policy at each hop. You are ready to continue if inner timeouts are shorter than outer ones and the worst case including retries still fits in 1 second.

## Fallbacks and graceful degradation

When a dependency fails, what is the best **partial** experience?

| Feature fails | Degraded behavior |
|---|---|
| Recommendations service | Show popular items (cached static list) or hide the section |
| Reviews service | Show product without reviews |
| Personalization | Show default content |
| Search | Show category browsing; or results from a stale index |
| Payment provider A | Route to payment provider B |
| Real-time updates | Fall back to polling |

Identify **critical paths** (login, checkout, sending a message) versus **nice-to-have** features, and make sure nice-to-haves can never break critical paths.

## Bulkheads and isolation

Like watertight compartments on a ship: isolate resources so one overloaded part cannot sink everything.

- Separate connection pools / thread pools per dependency.
- Separate worker queues per job type (slow PDF generation cannot block password-reset emails).
- Separate deployments for critical and non-critical services.
- **Cell-based architecture**: split users into independent cells (each a full copy of the stack serving a subset of users), so a bad deploy or failure affects only one cell.

## Load shedding and backpressure

When demand exceeds capacity, serving everyone slowly means serving **no one** well (all requests time out). Better to reject some requests fast:

- **Load shedding**: when queue length/latency/CPU crosses a threshold, return `503` immediately for low-priority traffic (keep checkout, drop analytics).
- **Admission control and concurrency limits** per service (adaptive limits like Netflix's concurrency-limits).
- **Backpressure**: slow down producers when consumers fall behind (bounded queues, pausing consumption).
- **Queue-based load leveling**: accept work into a durable queue and process at a sustainable rate.

## Redundancy and failover

| Level | Protection against | Approach |
|---|---|---|
| Multiple instances | Server crash | ≥ 2–3 instances behind a load balancer |
| Multiple availability zones (AZs) | Data center failure | Spread instances and database replicas across 2–3 AZs (the standard baseline in cloud) |
| Multiple regions | Region-wide outage, disaster | Active-passive (warm standby) or active-active; costly and complex |

**Recovery objectives:**

- **RPO** (Recovery Point Objective): how much data can we lose? (minutes of writes)
- **RTO** (Recovery Time Objective): how long can we be down?

Backups are only real if **restores are tested** regularly. Use point-in-time recovery for databases; keep backups in a separate account/region (protection against ransomware and mistakes).

## Safe deployments

Most outages are caused by **changes** (deploys, config changes, migrations). Reduce the blast radius:

- **Progressive delivery**: canary releases (1% → 10% → 50% → 100%) with automatic rollback on error-rate/latency regressions.
- **Blue-green** deployments for instant switchback.
- **Feature flags** to decouple deploy from release and to kill features instantly.
- **Backward-compatible** database migrations (expand–contract) and API changes.
- **Config changes** treated like code: reviewed, versioned, rolled out gradually.

## Overload scenarios worth knowing

| Scenario | Cause | Defense |
|---|---|---|
| **Thundering herd** | Many clients act at once (cache expiry, reconnect after outage, cron at midnight) | Jitter, request coalescing, staggered schedules |
| **Retry storm** | Retries multiply load during an incident | Backoff + jitter, retry budgets, circuit breakers |
| **Metastable failure** | System stays broken after the trigger ends (retries keep it overloaded) | Load shedding, shedding retries first, manual capacity boost |
| **Cold start** | New instances with empty caches overwhelm the DB | Cache warming, gradual traffic ramp |
| **Hot key/partition** | Viral content | Caching, key splitting, rate limits |

## Chaos engineering

Deliberately inject failures (kill instances, add latency, break a dependency) in controlled experiments to verify resilience **before** real incidents do. Start in staging with game days; mature teams run small experiments in production with safeguards (Netflix Chaos Monkey, AWS Fault Injection Service, Gremlin, LitmusChaos).

## Incident response (brief)

When things break: detect (alerts on SLO burn), **mitigate first** (roll back, fail over, shed load) and find root cause later, communicate status, then write a **blameless postmortem**: timeline, impact, contributing causes, and action items that make the failure less likely or less harmful. Book 08 covers operations.

## What comes next

You now have the full design toolkit: estimation, scaling, data, async processing and reliability. Chapters 6–8 apply it to classic case studies, starting with a URL shortener and a notification system.

!!! summary "Chapter summary"
    - Assume failure; contain it; recover automatically; degrade gracefully.
    - Define SLIs/SLOs per journey; use error budgets to balance speed and reliability.
    - Timeouts on every call; deadlines propagate; retries only for idempotent, transient failures with backoff, jitter, limits and budgets.
    - Circuit breakers fail fast; fallbacks give partial experiences; bulkheads and cells isolate failures.
    - Shed load and apply backpressure under overload.
    - Redundancy across AZs (and regions when needed); define RPO/RTO; test restores.
    - Most outages come from changes: canaries, flags, compatible migrations.

!!! exercise "Exercises"
    1. Wrap an HTTP call in a timeout, retry with exponential backoff and jitter, and a circuit breaker; simulate a failing dependency and graph behavior.
    2. Define SLIs and SLOs for a food delivery app's three most important journeys.
    3. Plan a degraded mode for an e-commerce product page when each of its five dependencies fails.

!!! quiz "Quiz"
    1. Three services in series each have 99.9% availability. What is the combined availability, and how many minutes of downtime per 30 days does that allow?
    2. Each of 3 layers retries failed calls 3 times (4 attempts). The bottom service fails everything. How many attempts reach it per user request?
    3. What are the three states of a circuit breaker and what triggers each transition?
    4. Recommendations are down. What should the product page do, and why is that better than returning 500?
    5. Why is a canary release of 1% for 10 minutes a strong defence against bad deploys, and what must you watch during it?
