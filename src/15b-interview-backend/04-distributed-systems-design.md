# Distributed Systems and System Design Cases

## Where we are

Chapter 3 covered single-service performance. This chapter covers distributed systems concepts (CAP and PACELC, consistency models, consensus, partitioning, idempotency and sagas) and system design interview cases (URL shortener, chat, feed, rate limiter and others) with a repeatable approach. The source is Book 06, with depth in Book 22.

Ideas this chapter uses:

- **Partition (network)**: nodes that cannot reach each other, forcing a choice between consistency and availability (Book 06, Chapter 3).
- **Back-of-the-envelope estimation**: rough calculations of traffic, storage and bandwidth (Book 06, Chapter 1).
- **Saga**: a sequence of local transactions with compensating actions instead of one distributed transaction (Book 06, Chapter 4).

## Concepts

### Q1. Explain the CAP theorem. [M]

When a network partition happens, a distributed data system must choose between **consistency** (every read sees the latest write, or errors) and **availability** (every request gets a non-error response, possibly stale). Partitions cannot be ruled out, so the real choice is CP or AP behavior during partitions. **PACELC** adds: even without partitions, there is a trade-off between latency and consistency. In practice, systems tune consistency per operation (for example, strongly consistent payments, eventually consistent like counts).

### Q2. What is eventual consistency? Give an example of handling it. [M]

Replicas may temporarily disagree but converge if no new writes occur. Example: after a user updates their profile, a read from a lagging replica shows old data. Handling: read-your-own-writes (read from the primary for that user for a short time, or use version tokens), monotonic reads (stick a user to one replica), and UI that tolerates delays (optimistic updates).

### Q3. How do you scale a web application from one server to millions of users? [M]

Steps, each driven by a measured bottleneck: separate the database from the app server; add a load balancer and multiple stateless app servers; add caching (CDN for static assets, Redis for hot data); add read replicas; move slow work to queues and workers; use object storage for files; partition or shard data when a single primary cannot handle writes; split into services where team or scaling boundaries justify it; go multi-region for latency and resilience. Add observability throughout.

### Q4. What does a load balancer do? L4 vs L7? [J/M]

Distributes traffic across healthy backend instances (round robin, least connections, consistent hashing), performs health checks, and often terminates TLS. Layer 4 balancers route TCP/UDP connections by IP and port — fast and protocol-agnostic. Layer 7 balancers understand HTTP — routing by path or header, sticky sessions, rewriting, WebSocket upgrades, WAF integration.

### Q5. What is consistent hashing? [M/S]

A way to map keys to nodes so that adding or removing a node moves only about 1/N of the keys, instead of nearly all (as with `hash % N`). Nodes and keys are placed on a hash ring; each key belongs to the next node clockwise; virtual nodes even out the distribution. Used in distributed caches, sharded databases and load balancing.

### Q6. Monolith vs microservices? [M/S]

A modular monolith is simpler to build, test, deploy and debug, with in-process calls and single-database transactions — the right default for most teams and products. Microservices allow independent deployment and scaling and team autonomy, at the cost of network failures, distributed data consistency, observability and operational complexity. Split when team size, deployment conflicts or very different scaling needs justify it, along clear domain boundaries.

### Q7. How do you handle a transaction that spans multiple services? [S]

Avoid distributed transactions (two-phase commit) in most systems. Use the **saga** pattern: a sequence of local transactions, each publishing an event or command; if a step fails, run compensating actions to undo previous steps (refund payment, release inventory). Orchestration (a central coordinator) or choreography (services react to events). Combine with the outbox pattern and idempotent consumers.

### Q8. What resilience patterns do you know? [M/S]

Timeouts on every remote call; retries with backoff and jitter; circuit breakers (stop calling a failing dependency for a while); bulkheads (isolate resources so one failing dependency cannot exhaust everything); rate limiting and load shedding; fallbacks and graceful degradation; idempotency; health checks and automatic failover; redundancy across availability zones.

### Q9. How do distributed systems agree on a leader or a value? [S]

Consensus algorithms such as **Raft** and **Paxos** let a cluster agree on a log of operations despite node failures, as long as a majority (quorum) is available. They are used in etcd, ZooKeeper, Consul and in many databases for leader election and replicated state. Application developers usually use these systems rather than implementing consensus.

### Q10. What is a distributed lock, and what are the pitfalls? [S]

A lock shared across processes (Redis `SET key value NX PX`, etcd/ZooKeeper leases, or database advisory locks). Pitfalls: a lock holder can pause (GC, network) beyond the lock's expiry while another process acquires it. Use fencing tokens (monotonic numbers checked by the resource), prefer database constraints and transactions where possible, and design operations to be idempotent.

### Q11. How do you generate unique IDs in a distributed system? [M]

UUIDv4 (random, no coordination, poor index locality); **UUIDv7** or ULID (time-ordered, good index locality — a good default); Snowflake-style 64-bit IDs (timestamp + machine ID + sequence; compact and sortable, needs machine ID assignment); database sequences (simple, single point). Avoid exposing sequential IDs publicly when they reveal volume or enable enumeration.

## System design approach

A reliable structure for 45–60 minutes:

```text
1. Requirements (5–8 min): functional, non-functional (scale, latency, availability, consistency), out of scope
2. Estimates (3–5 min): users, QPS (read/write), storage, bandwidth — order of magnitude
3. API and data model (5–8 min)
4. High-level design (10 min): clients, load balancer, services, databases, caches, queues, CDN
5. Deep dives (15 min): the hardest parts the interviewer cares about
6. Trade-offs, bottlenecks, failure modes, monitoring (5 min)
```

Useful numbers: 1 day ≈ 86,400 s ≈ 10⁵ s; 1 million requests/day ≈ 12 QPS average (peak 2–10×); a single PostgreSQL primary handles thousands to tens of thousands of simple queries per second on good hardware; Redis handles ~100k operations/s per node.

!!! challenge "Checkpoint: a timed design"
    Do a 45-minute design of "a notification service sending 50 million notifications a day across email, SMS and push" using the approach in this chapter, timed and recorded. You are ready to continue if you covered requirements, estimates, API, data model, architecture, retries and deduplication, rate limits per provider, and at least two trade-offs.

## Case outlines

### C1. URL shortener

- Requirements: create short links, redirect fast, analytics; read-heavy (100:1).
- Estimates: 100M new links/month → ~40 writes/s; 4,000 redirects/s average.
- Design: code generation (random base62 with collision retry, or counter + encoding); key-value lookup with Redis cache; CDN/edge redirects for hot links; analytics events to a queue, aggregated asynchronously.
- Deep dives: cache hit ratio and negative caching; 301 vs 302 for analytics; abuse prevention; custom aliases uniqueness.

### C2. Rate limiter service

- Requirements: per-user/API-key limits, low latency, distributed across many API servers.
- Design: token bucket per key in Redis with atomic Lua scripts; local in-memory pre-check for hot keys; config service for limits; return 429 with headers.
- Deep dives: fixed vs sliding window vs token bucket accuracy; Redis failure mode (fail open vs closed); multi-region limits.

### C3. Chat system

- Requirements: 1:1 and group chat, online presence, delivery receipts, history, push notifications.
- Design: WebSocket gateway servers; message service persisting to a database partitioned by conversation (Cassandra/DynamoDB or sharded PostgreSQL); pub/sub (Redis or Kafka) to route messages to the gateway holding the recipient's connection; presence with heartbeats and TTL keys; push notification service for offline users.
- Deep dives: ordering per conversation (sequence numbers), idempotent sends, catch-up after reconnect, large groups fan-out, end-to-end encryption implications.

### C4. News feed

- Requirements: users follow others; home feed of recent posts ranked; high read volume.
- Design: fan-out on write (push post IDs into followers' feed caches) for most users; fan-out on read for celebrities with millions of followers (merge at read time); feed cache in Redis; ranking service; media on object storage + CDN.
- Deep dives: hybrid fan-out thresholds, feed pagination with cursors, ranking signals, cache memory sizing.

### C5. Notification system

- Requirements: email, SMS, push, in-app; user preferences; templates; rate limits; reliability.
- Design: API accepts notification requests → validation and preference checks → per-channel queues → channel workers calling providers → delivery status tracking; scheduling service; deduplication keys.
- Deep dives: retries and provider failover, quiet hours and time zones, priority queues, idempotency, analytics.

### C6. Other cases to practise

Distributed cache; web crawler; typeahead suggestions service; ride-hailing dispatch (geospatial indexing); ticket booking with seat locking; payment system (ledger, idempotency, reconciliation); video streaming (transcoding pipeline, CDN, adaptive bitrate); file storage and sync (chunking, deduplication, metadata service); metrics and logging system; leaderboard; ad click aggregation (stream processing, exactly-once effects).


## What comes next

Chapter 5 covers the operational side that senior interviews increasingly include: Linux, containers, cloud, observability, reliability and security.

!!! quiz "Quiz"
    1. Estimate storage for a URL shortener with 100 million new links per month kept for 5 years, at 500 bytes per link.
    2. Explain why exactly-once delivery is not achievable over a network, and what systems do instead.
    3. How does consistent hashing reduce data movement when adding a node?
    4. In a chat system, how do you order messages within a conversation across multiple servers?
    5. Design a distributed rate limiter at 1 million requests per second. What are the trade-offs between accuracy and latency?
