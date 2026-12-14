# Node.js, Caching, Queues and Performance

## Where we are

Chapter 2 covered databases. This chapter covers Node.js internals (event loop, worker threads, streams, memory), caching (strategies, invalidation, stampedes), queues and asynchronous processing (delivery guarantees, idempotent consumers, retries) and performance (profiling, latency percentiles). The source chapters are Book 05, Chapters 1 and 7, Book 06, Chapter 2 and Book 07.

Ideas this chapter uses:

- **Blocking the event loop**: long synchronous work that stops Node from handling any other request (Book 05, Chapter 1).
- **Cache-aside**: the application reads from cache first and fills it from the database on a miss (Book 06, Chapter 2).
- **At-least-once delivery**: a message may be delivered more than once, so consumers must be idempotent (Book 05, Chapter 7).

## Node.js

### Q1. How does Node.js handle many concurrent requests with one thread? [J/M]

Node runs JavaScript on a single thread with an event loop. I/O (network, files, timers) is non-blocking: Node starts the operation, registers a callback, and continues with other work; the operating system (epoll/kqueue) or libuv's thread pool completes the I/O and queues the callback. This makes Node efficient for I/O-heavy workloads with many concurrent connections. CPU-heavy work blocks the loop and every request waits.

### Q2. What blocks the event loop, and how do you avoid it? [M]

Synchronous CPU work (large JSON parsing/stringifying, image processing, crypto with sync APIs, complex regexes, big loops), synchronous file APIs, and catastrophic regex backtracking. Avoid by using async APIs, streaming large data, moving CPU work to worker threads or separate services/queues, chunking work, and monitoring event-loop delay (`perf_hooks.monitorEventLoopDelay`).

### Q3. Explain the phases of the Node event loop and `process.nextTick`. [S]

Phases: timers (`setTimeout`/`setInterval`), pending callbacks, poll (I/O), check (`setImmediate`), close callbacks. Between each callback, Node drains the `process.nextTick` queue and then the promise microtask queue. `nextTick` runs before promise callbacks; overusing it can starve I/O.

### Q4. What are streams and why use them? [M]

Streams process data piece by piece instead of loading everything into memory: readable, writable, duplex and transform streams. They handle **backpressure** (a fast producer pauses when a slow consumer's buffer is full). Use them for file uploads/downloads, large CSV processing, proxying and compression; compose with `stream.pipeline()` for proper error handling.

### Q5. How do you scale a Node.js service? [M]

Run multiple processes: several containers or instances behind a load balancer (or the cluster module on one machine), keeping the service stateless (sessions in Redis/DB, files in object storage). Use worker threads or job queues for CPU work, caching for hot reads, connection pooling, and autoscaling on CPU or request metrics.

### Q6. How do you handle errors and graceful shutdown in Node? [M]

Handle errors in every async path (try/catch around await, error middleware); log unhandled rejections and uncaught exceptions, then exit and let the process manager restart (state may be corrupted). Graceful shutdown on `SIGTERM`: stop accepting new connections, mark readiness false, finish in-flight requests with a timeout, close database pools and queues, then exit.

## Caching

### Q7. What caching strategies do you know? [M]

**Cache-aside** (lazy loading): read cache; on miss read DB and populate — most common. **Read-through**: the cache loads from the DB itself. **Write-through**: write cache and DB together (fresh cache, slower writes). **Write-behind**: write cache, persist asynchronously (fast, risk of loss). **Refresh-ahead**: refresh popular keys before expiry. Layers: browser, CDN, application memory, distributed cache (Redis), database buffer cache.

### Q8. How do you handle cache invalidation? [M/S]

TTLs as a safety net; explicit invalidation (delete keys) after writes; versioned keys (`product:42:v7`); event-driven invalidation from change streams. Prefer deleting over updating cached values on writes to avoid races, and accept bounded staleness where the product allows. Be clear about which data may be stale and for how long.

### Q9. What is a cache stampede and how do you prevent it? [M/S]

When a hot key expires, many requests miss at once and overload the database. Prevent with request coalescing (single-flight: one request recomputes, others wait), locks around recomputation, early probabilistic refresh, stale-while-revalidate (serve stale while one refreshes), and TTL jitter so keys do not expire together.

### Q10. What should and should not be cached? [J/M]

Cache data that is read often, expensive to compute, and tolerant of some staleness: product catalogs, configuration, computed aggregates, rendered pages, external API responses. Be careful with personalized or permission-dependent data (include user or tenant in keys, or do not share), and do not cache errors for long. Never cache data across users unless it is truly the same for all of them.

### Q11. What eviction policies exist? [J]

LRU (least recently used — common default), LFU (least frequently used), FIFO, random, TTL-based. Redis offers `allkeys-lru`, `volatile-lru`, `allkeys-lfu` and others; choose based on access patterns and whether all keys are cacheable.

!!! challenge "Checkpoint: find the blocker"
    Write a Node endpoint that does a 200 ms synchronous computation, load-test it with 50 concurrent connections, and observe latency for a separate fast endpoint. Then move the computation to a worker thread. You are ready to continue if you can show the fast endpoint's p99 before and after.

## Queues and asynchronous processing

### Q12. Why use a message queue? [J/M]

To decouple producers from consumers, absorb traffic spikes (buffering), process slow work in the background (emails, image processing, reports), retry failures without losing work, and scale consumers independently. Examples: SQS, RabbitMQ, BullMQ on Redis, Kafka (a log, used for event streaming), cloud Pub/Sub.

### Q13. Queue vs log-based streaming (Kafka)? [M/S]

A queue delivers each message to one consumer and removes it once acknowledged — work distribution. A log (Kafka) appends messages durably to partitions; consumers track offsets and can replay; many consumer groups read the same stream independently; ordering is guaranteed per partition. Use queues for tasks, logs for event streaming, multiple subscribers, replay and high throughput.

### Q14. Explain delivery guarantees: at-most-once, at-least-once, exactly-once. [M]

At-most-once: messages may be lost, never duplicated. At-least-once: never lost, may be duplicated — the common practical choice. Exactly-once delivery end to end is generally not achievable across systems; we achieve exactly-once **effects** with at-least-once delivery plus **idempotent consumers** (deduplicate by message ID, upserts, unique constraints) or transactional processing within one system.

### Q15. What is a dead-letter queue? [J/M]

A queue where messages go after failing processing a number of times (poison messages), so they do not block or endlessly retry. Monitor it, alert on growth, inspect and fix, then replay.

### Q16. What is the transactional outbox pattern? [M/S]

The problem: you need to update the database and publish an event, but doing both separately can leave them inconsistent (DB committed, publish failed). Solution: in the same database transaction, write the business change and an `outbox` row describing the event; a separate relay process (polling or change data capture) publishes outbox rows to the broker and marks them sent. Delivery is at-least-once, so consumers are idempotent.

### Q17. How do you implement retries correctly? [M]

Retry only transient failures (timeouts, 429, 503), with exponential backoff and jitter, a maximum number of attempts, and an overall deadline. Make operations idempotent so retries are safe. Avoid retry storms with circuit breakers and retry budgets, and do not retry at every layer simultaneously.

## Performance

### Q18. An API endpoint got slow. How do you investigate? [M/S]

Confirm and quantify with metrics (latency percentiles, which endpoint, since when, which deploy). Use traces to see where time goes (database, external calls, CPU). Check database slow queries and plans, connection pool saturation, cache hit rates, event-loop delay or CPU profiles (flame graphs), GC pauses, and downstream dependencies. Form hypotheses, test one at a time, fix, and verify with the same metrics. Add alerts or tests so it does not silently regress.

### Q19. What are p50, p95 and p99 latency, and why not use averages? [J/M]

Percentiles: p95 is the latency that 95% of requests are faster than. Averages hide the slow tail that real users feel; with many requests per page or many backend calls per request, tail latency dominates the experience. Track p50 for typical, p95/p99 for tail; set SLOs on them.

### Q20. How do you load test, and what do you look for? [M]

Define realistic scenarios and target load (from production traffic and growth estimates); use tools like k6, Gatling or Locust; ramp up gradually; test against a production-like environment. Watch throughput, latency percentiles, error rates and resource saturation (CPU, memory, DB connections, queue depth). Find the bottleneck and the breaking point, fix, and repeat; use results for capacity planning.


## What comes next

Chapter 4 moves from one service to many: distributed systems concepts and full system design interview cases.

!!! quiz "Quiz"
    1. Why does `JSON.parse` of a 50 MB body hurt all users of a Node server, and what are the fixes?
    2. A popular cache key expires and 5,000 requests hit the database at once. What is this and three fixes?
    3. A consumer charges a card, then crashes before acknowledging the message. What happens, and how do you make it safe?
    4. Why report p99 latency instead of the average?
    5. When is a queue the wrong choice for communication between services?
