# Scaling Building Blocks: Load Balancers, Horizontal Scaling, Caching and CDNs

## Where we are

Chapter 1 showed with estimates that large systems need many machines. This chapter covers the building blocks for scaling the stateless tier: load balancers that spread traffic, stateless servers that can be added and removed (Book 05, Chapter 1), caching layers (Book 04, Chapter 5 and Book 05, Chapter 7), CDNs, rate limiting and API gateways.

Ideas this chapter uses:

- **Stateless server**: a server that keeps no user data between requests, so any instance can serve any request (Book 05, Chapter 1).
- **Health check**: a periodic request a load balancer makes to decide whether an instance should receive traffic.
- **Token bucket**: a rate-limiting algorithm where tokens refill at a fixed rate and each request spends one; it allows short bursts up to the bucket size.

## First principle: scale by adding machines, not bigger machines

- **Vertical scaling** (scale up): a bigger server (more CPU, RAM). Simple, no code changes — but has a ceiling, gets expensive, and is a single point of failure.
- **Horizontal scaling** (scale out): more servers behind a load balancer. No hard ceiling, tolerates failures — but requires **stateless** services and distributed data.

Real systems do both: scale up until it is uneconomical, scale out the stateless tiers early, and scale out data stores carefully.

!!! tip "Start simple"
    One well-sized server with PostgreSQL handles more than most startups ever need. Do not design for 100 million users on day one. Design so that the **next** 10× growth is a known path.

## Load balancers

A **load balancer** distributes incoming requests across multiple servers and stops sending traffic to unhealthy ones.

| Layer | Works on | Examples | Can do |
|---|---|---|---|
| **L4** (transport) | TCP/UDP connections (IP + port) | AWS NLB, HAProxy (TCP mode) | Very fast; no knowledge of HTTP |
| **L7** (application) | HTTP requests | AWS ALB, Nginx, Envoy, HAProxy, Cloudflare, Traefik | Route by path/host/header, TLS termination, retries, compression, rate limiting |

### Balancing algorithms

| Algorithm | Behavior | Use |
|---|---|---|
| Round robin | Next server in order | Equal servers, similar requests |
| Weighted round robin | More traffic to stronger servers | Mixed instance sizes, canary releases |
| Least connections / least outstanding requests | Server with the fewest active requests | Variable request durations |
| IP hash / consistent hashing | Same client/key → same server | Session affinity, caches |
| Power of two random choices | Pick 2 random servers, use the less loaded | Simple and effective at scale |

### Health checks

The load balancer calls `/health/ready` periodically; failing instances are removed from rotation. Readiness should check critical dependencies **lightly** (do not make every health check run a heavy DB query, or a DB slowdown will mark all servers unhealthy at once — a cascading failure).

### Sticky sessions

Routing the same user to the same server ("session affinity") is a workaround for stateful servers. Avoid it: store sessions in Redis/DB so any server works. Sticky routing remains useful for WebSockets and in-memory per-entity state (e.g., a document collaboration room).

## Stateless application tier and autoscaling

With state moved out (DB, cache, object storage), app servers become interchangeable:

- **Autoscaling** adds/removes instances based on CPU, request rate, or queue depth.
- Instances must **start fast** and **shut down gracefully** (drain connections on SIGTERM).
- Watch the **downstream limits**: 50 app instances × 20 DB connections each = 1,000 connections — more than PostgreSQL handles well. Use connection poolers (PgBouncer, RDS Proxy).

## Caching layers

Caching appears at every level (Book 04 covered browser/CDN; Book 05 covered Redis basics):

```text
Client cache → CDN → API gateway cache → in-process cache (per instance) → distributed cache (Redis) → DB buffer cache
```

### Where to cache in a design

| What | Where | Notes |
|---|---|---|
| Static assets, media | CDN | Long TTLs, hashed names |
| Public API responses | CDN / gateway | Short TTL + stale-while-revalidate |
| Hot objects (user profiles, product details) | Redis | Cache-aside, invalidate on write |
| Computed results (feeds, recommendations, counts) | Redis | Precomputed by workers |
| Tiny, very hot config | In-process memory | Refresh periodically; avoids network hops |
| Sessions, rate-limit counters | Redis | TTLs |

### Cache sizing

Use the **80/20 rule** as a first guess: 20% of items get 80% of reads. Cache size ≈ 20% of daily read working set. Example: 50,000 product reads/s across 10M products, each 2 KB → caching the hottest 2M products needs ~4 GB — one Redis node.

### Consistency between cache and database

Caches are **eventually consistent** copies. Strategies:

- **TTL**: accept staleness up to N seconds.
- **Invalidate on write** (delete the key after updating the DB). Race: a reader may repopulate the cache with old data between the DB write and delete → delete again after a short delay ("delayed double delete") or use versioned keys.
- **Change data capture (CDC)**: stream DB changes (Debezium, logical replication) to invalidate/update caches reliably.
- For data that must be strongly consistent (balances, inventory at checkout), **read from the primary database**, not the cache.

!!! challenge "Checkpoint: compute a cache's effect"
    A service handles 20,000 reads per second; the database can handle 4,000. Compute the minimum cache hit ratio needed, and the database load if the hit ratio drops from 95% to 80% after a cache restart. You are ready to continue if you can explain why a cold cache can take down the database.

## Content Delivery Networks (CDNs)

A CDN caches content at **edge locations** worldwide. Users fetch from a nearby edge (10–30 ms) instead of your origin (maybe 200+ ms away).

- **Pull CDN** (most common): edge fetches from origin on a miss, caches by headers.
- **Push CDN**: you upload content to the CDN ahead of time.
- Beyond caching: TLS termination, HTTP/3, DDoS protection, WAF, image optimization, edge compute (Workers).

In designs: all static assets and user media go through a CDN; public, cacheable API responses can too; personalized responses bypass it.

## Rate limiting

Rate limiting protects services from abuse, accidental overload, and runaway clients, and enforces fair usage and pricing tiers.

### Algorithms

| Algorithm | How | Trait |
|---|---|---|
| **Fixed window** | Count requests per key per minute window | Simple; bursts at window edges (2× limit) |
| **Sliding window log** | Store timestamps of each request; count those in the last 60 s | Accurate; memory-heavy |
| **Sliding window counter** | Weighted mix of current and previous window counts | Accurate enough, cheap — widely used |
| **Token bucket** | Bucket refills at rate r up to capacity b; each request takes a token | Allows bursts up to b, average rate r — very common (APIs, AWS) |
| **Leaky bucket** | Requests queue and drain at a constant rate | Smooths output |

```lua
-- Token bucket in Redis (atomic via Lua): KEYS[1]=bucket key; ARGV: capacity, refill_per_sec, now_ms
local data = redis.call("HMGET", KEYS[1], "tokens", "ts")
local capacity, rate, now = tonumber(ARGV[1]), tonumber(ARGV[2]), tonumber(ARGV[3])
local tokens = tonumber(data[1]) or capacity
local ts = tonumber(data[2]) or now
tokens = math.min(capacity, tokens + (now - ts) / 1000 * rate)
local allowed = tokens >= 1
if allowed then tokens = tokens - 1 end
redis.call("HSET", KEYS[1], "tokens", tokens, "ts", now)
redis.call("PEXPIRE", KEYS[1], math.ceil(capacity / rate * 1000) + 1000)
return allowed and 1 or 0
```

Design decisions: **key** (user ID, API key, IP, endpoint), **where** (API gateway/edge for coarse limits, service level for business limits), **response** (`429` with `Retry-After` and `RateLimit-*` headers), **distributed accuracy** (central Redis vs local approximations), and **fail-open vs fail-closed** if the limiter's store is down.

## API gateways

An **API gateway** is a specialized L7 proxy in front of services: authentication (validating tokens), rate limiting, routing to services, request/response transformation, API keys and quotas, logging and metrics. Examples: Kong, AWS API Gateway, Apigee, Envoy-based gateways, Cloudflare. In microservice architectures, the gateway is the single entry point; a **BFF** may sit behind it per client type.

## Putting it together: a scalable web service baseline

```text
           ┌───────────── CDN (static, media, cacheable GETs; WAF; DDoS) ─────────────┐
 Users ───►│                                                                          │
           └───────────────────────────────┬──────────────────────────────────────────┘
                                           ▼
                                  L7 load balancer / API gateway (TLS, auth, rate limits)
                                           │
                          ┌────────────────┼────────────────┐
                          ▼                ▼                ▼
                       API pod          API pod          API pod      (stateless, autoscaled)
                          │  \             │               /
                          │   └──── Redis (cache, sessions, rate limits)
                          ▼
              PostgreSQL primary ──replication──► read replicas
                          │
                 Queue ──► workers ──► object storage / email / search index
```

## What comes next

The stateless tier scales by adding servers. Data does not scale that easily: one database becomes the limit for reads, writes and storage. Chapter 3 covers replication, partitioning, consistency models and the CAP theorem.

!!! summary "Chapter summary"
    - Scale vertically first; scale stateless tiers horizontally; scale data carefully.
    - Load balancers (L4/L7) distribute traffic with health checks; avoid sticky sessions by externalizing state.
    - Autoscale stateless instances; protect downstream limits (DB connections).
    - Cache at every layer; size with 80/20; manage staleness with TTL, invalidation or CDC.
    - CDNs serve static and media globally and protect the origin.
    - Rate limiting: token bucket or sliding window, keyed per client, returning 429.
    - API gateways centralize cross-cutting concerns at the edge.

!!! exercise "Exercises"
    1. Configure Nginx as a load balancer for three local instances of your Book 05 API; kill one and observe.
    2. Implement and test the Redis token bucket for 10 requests/second with burst 20.
    3. Calculate cache size for 1M hot items of 4 KB each with 20% hot set; how many Redis nodes of 16 GB?

!!! quiz "Quiz"
    1. Compare L4 and L7 load balancers: what can each see, and when do you need L7?
    2. A token bucket has capacity 100 and refills at 10 tokens per second. A client sends 150 requests instantly, then 1 per 50 ms. How many of the first 150 succeed, and what steady rate is allowed afterwards?
    3. Why does sticky-session load balancing make autoscaling and failover harder?
    4. A CDN caches product images for a day. A seller replaces an image at the same URL. What do users see, and how should image URLs be designed?
    5. Where should rate limits be enforced in a system with an API gateway and 20 service instances, and why must the counters be shared?
