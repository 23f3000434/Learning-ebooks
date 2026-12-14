# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## The System Design Framework and Back-of-the-Envelope Estimation

**Checkpoint.** Reads: 50M × 100 = 5 × 10⁹ per day ÷ 86,400 ≈ 58,000 QPS average, about 174,000 peak. Uploads: 5M per day ≈ 58 per second. Storage: 5M × 2 MB = 10 TB per day, about 3.65 PB per year (before replication and resized copies).

1. Average 300M ÷ 86,400 ≈ 3,472 QPS; peak ≈ 17,400 QPS. 17,400 ÷ 800 ≈ 22 instances. To survive losing one of 3 zones, the remaining two must carry everything: 22 × 3/2 = 33 instances (11 per zone).
2. 1.3 KB × 500M ≈ 650 GB per day ≈ 237 TB per year; with 3 replicas ≈ 712 TB.
3. 5,000 IOPS is 5% of capacity: not the bottleneck. With 4 reads each, 20,000 IOPS (20%), still fine, though latency per request rises.
4. They decide the architecture: a read-heavy system leans on caches and replicas; a write-heavy one on partitioning and queues; strong consistency limits replication and caching choices.
5. Key generation and collisions, the read path and caching for redirects (hot links), analytics at high write volume, custom aliases and abuse prevention.

## Scaling Building Blocks: Load Balancers, Horizontal Scaling, Caching and CDNs

**Checkpoint.** Hit ratio ≥ 1 − 4,000/20,000 = 80%. At 95%, the database gets 1,000 reads/s; at 80%, 4,000 reads/s (exactly its limit). A cold cache sends nearly all 20,000 reads/s to the database.

1. L4 sees IP addresses and ports (TCP/UDP) and forwards connections; L7 sees HTTP (paths, headers, cookies) and can route by path, terminate TLS, retry and balance per request. You need L7 for path-based routing, HTTP/2/gRPC request balancing and header-based decisions.
2. 100 succeed immediately (the bucket), 50 are rejected. Afterwards, 10 tokens per second allow 10 requests per second; at 20 per second, about half are rejected.
3. Users are tied to specific instances, so load stays uneven when instances are added, and sessions are lost when an instance fails or is removed. Keep sessions in a shared store instead.
4. They keep seeing the old image until the cache expires. Use versioned or content-hashed URLs, so a new image gets a new URL (and old ones can be cached forever).
5. At the edge (gateway) for coarse limits, using a shared store (such as Redis) for counters; otherwise each instance enforces its own limit and the effective limit is 20× higher.

## Data at Scale: Replication, Partitioning, Consistency and CAP

**Checkpoint.** Sharding by `buyer_id` makes "my orders" fast but "seller's orders" scatter-gather; you can maintain a separate copy indexed by seller (denormalised read model).

1. Read-your-writes consistency. Read from the primary for a short time after a user's write (or for that user's own data), or route reads to a replica that has caught up to the write's position (session tokens/LSN).
2. With modulo, a key stays only if `hash % 4 == hash % 5`, which holds for about 1 in 5 keys, so roughly 80% of keys move. With consistent hashing, about 1/5 of keys move (only those claimed by the new shard).
3. Rejecting writes keeps consistency (CP); accepting on both sides keeps availability (AP) but balances can diverge (double spending). For balances, choose CP.
4. Each shard would generate the same numbers, so IDs collide. Use UUIDv7 (time-ordered random IDs) or a Snowflake-style ID (timestamp + machine ID + sequence).
5. It blocks if the coordinator fails, couples availability of all participants, and holds locks across network calls. Sagas (local transactions with compensating actions) and the outbox pattern replace it.

## Asynchronous Systems, Event Streaming and Microservices

**Checkpoint.** Order of compensation is reverse order of the steps: release inventory if payment fails; refund and release if shipping cannot be booked.

1. The order exists but no event is published, so downstream services never hear about it. With the outbox pattern, the event is written to an outbox table in the same transaction as the order, and a separate relay publishes it (at least once).
2. 6 consumers are active (one per partition); 4 are idle. Ordering is guaranteed only within a partition, so messages that must stay ordered need the same partition key (for example `order_id`).
3. Give each message a unique ID and record processed IDs (in the same transaction as the credit), skipping duplicates; or make the operation idempotent by design.
4. Choreography: each service reacts to events from others; no central coordinator, but the flow is hard to see and change. Orchestration: a coordinator tells each service what to do; the flow is explicit but the orchestrator is extra infrastructure and can become a bottleneck of logic.
5. Which parts need to scale or deploy independently? Do they have the platform (CI/CD, observability, on-call) to run 15 services? Are the boundaries stable business domains, or would features require changes across many services?

## Reliability: Designing Systems That Survive Failure

**Checkpoint.** If the database call has a 300 ms timeout and one retry, the recommendation service needs at least 600 ms plus its own work, so its caller's timeout must be larger, and the edge's largest.

1. 0.999³ ≈ 0.997, i.e. 99.7%. 0.3% of 43,200 minutes ≈ 130 minutes per 30 days.
2. 4 × 4 × 4 = 64 attempts per user request.
3. Closed (calls flow; failures are counted), open (after the failure threshold, calls fail immediately for a cool-down), half-open (after the cool-down, a few trial calls; success closes it, failure opens it again).
4. Render the page without recommendations (or with cached/popular items). The core function, buying the product, keeps working; failing the whole page for an optional feature turns a partial failure into a full outage.
5. A bad version affects only 1% of users, and automated comparison of error rate and latency against the stable version detects regressions within minutes, then rolls back. Watch error rates, latency, saturation and key business metrics.

## Case Studies: URL Shortener and Notification System

**Checkpoint.** A counter (with ranges handed out to servers) never collides and scales by allocating blocks; random keys avoid predictability but need a uniqueness check.

1. 1% of 3.5 × 10¹² = 3.5 × 10¹⁰ codes; at 1.2 × 10⁹ per year that takes about 29 years.
2. 302: browsers cache 301 permanently and stop asking the shortener, so clicks would not be counted after the first visit.
3. An in-memory cache (Redis) in front of the database for hot links, plus CDN or edge caching of redirects with short TTLs; the skewed distribution means a small cache serves most reads.
4. Requests just enqueue notifications and return; SMS workers back off and retry with limits while other channels keep working (separate queues per channel act as bulkheads). The user-facing API stays fast.
5. In a preferences and rate-limit check in the notification service before sending, using per-user counters (with daily expiry) and the user's stored time zone to delay or drop messages during quiet hours.

## Case Studies: Chat System and Social News Feed (Backend)

**Checkpoint.** Partition by conversation ID and sort by sequence number (descending for latest-first reads).

1. Writing the post into 50 million feeds at once takes minutes and huge write capacity. Hybrid: fan out on write for normal users, and merge celebrities' posts at read time.
2. A presence service tracks which users have active connections (and on which server). If the recipient is connected, deliver over the socket; otherwise send a push notification through the mobile provider.
3. On the server, by assigning a per-conversation sequence number when the message is accepted (a single ordering point per conversation).
4. 100M × 40 × 100 bytes = 400 GB per day ≈ 146 TB per year.
5. IDs are small, posts can be edited or deleted without updating millions of cached feeds, and post content is cached once and shared.

## Case Studies: Ride Hailing, Payments, Video Streaming, Search — and Practice Problems

**Checkpoint.** The webhook (or a status query) is the source of truth for payment; the order stays "pending" until it arrives, and duplicate webhooks are deduplicated by event ID.

1. 200,000 ÷ 4 = 50,000 writes per second. Locations change constantly and only the latest matters; in-memory geo indexes handle the write rate and nearby queries cheaply, while a relational table would be overwhelmed by updates.
2. Entries can be audited and reconciled; every change is traceable; concurrent updates are simpler to make correct; and mistakes are corrected with new entries rather than lost by overwriting.
3. 600 s ÷ 4 s = 150 segments per quality, × 5 = 750 segment files. Segments are small cacheable files that CDNs serve efficiently, and the player can switch quality at each segment boundary as bandwidth changes.
4. A trie (or prefix index) where each prefix node stores the precomputed top-k completions by popularity, held in memory and rebuilt periodically from search logs; queries are a single lookup by prefix.
5. Algorithm (token bucket or sliding window), where counters live (Redis, local with sync), limit keys (user, IP, API key), consistency versus latency of shared counters, behaviour when the limiter is down (fail open or closed), and response headers (`429`, `Retry-After`).
