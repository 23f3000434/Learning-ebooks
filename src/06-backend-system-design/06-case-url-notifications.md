# Case Studies: URL Shortener and Notification System

## Where we are

Chapters 1–5 gave the framework and the building blocks. This chapter applies them to two classic designs. A URL shortener is read-heavy and tests key generation, caching and analytics at scale. A notification system tests queues, fan-out, retries, user preferences and third-party providers.

Ideas this chapter uses:

- **Base62**: encoding numbers with 62 characters (a–z, A–Z, 0–9); 7 characters give 62⁷ ≈ 3.5 × 10¹² possible codes.
- **HTTP redirect**: `301` (permanent, cacheable by browsers) and `302` (temporary) responses that send the browser to another URL (Book 00, Chapter 6).
- **Fan-out**: one event producing many deliveries, such as one notification to many users or channels.

## Part 1: Design a URL Shortener (like bit.ly)

### Requirements

**Functional:** create a short URL for a long URL (optional custom alias, optional expiry); redirect short → long; basic click analytics.

**Non-functional:** very low redirect latency (< 50 ms at p99 from the edge); highly available redirects (99.99%); short codes unpredictable enough to prevent enumeration; scale below.

### Estimation

- 100M new URLs/month → ~40 writes/s (peak ~200/s).
- Read:write 100:1 → ~4,000 redirects/s (peak ~20,000/s).
- Storage: 100M × 12 months × 5 years × ~500 bytes ≈ **3 TB**.
- Code length: base62 (`a–z A–Z 0–9`); 62⁷ ≈ 3.5 trillion codes → 7 characters is plenty.

### API

```text
POST /api/urls        { longUrl, customAlias?, expiresAt? }  → 201 { code, shortUrl }
GET  /{code}          → 301/302 Location: longUrl  (404 if unknown/expired)
GET  /api/urls/{code}/stats → { clicks, byDay[], byCountry[] }
```

**301 vs 302**: 301 (permanent) lets browsers cache the redirect — less load, but you lose analytics on repeat clicks and cannot change the target. Most shorteners use **302** (or 307) for analytics and flexibility, with a CDN caching briefly.

### Data model

```text
urls(code PK, long_url, user_id, created_at, expires_at)     ← key-value access by code
clicks → event stream → aggregated tables (code, day, country, count)
```

Access is pure key lookup → any database works: PostgreSQL (fine for 3 TB with partitioning), or DynamoDB/Cassandra for effortless horizontal scale.

### Generating codes

| Approach | How | Trade-offs |
|---|---|---|
| **Hash the long URL** (MD5/SHA → base62, take 7 chars) | Deterministic | Collisions must be detected and resolved; same URL → same code (may be desired or not) |
| **Counter + base62 encoding** | A global unique ID (DB sequence, Snowflake, or ID ranges per server) → base62 | No collisions, short; sequential codes are **guessable** → scramble with a bijective function (e.g., multiply by a large prime mod 62⁷, or Feistel/Hashids/Sqids) |
| **Random codes** | 7–8 random base62 chars; insert with uniqueness constraint; retry on collision | Simple, unguessable; collision probability low while the space is mostly empty |

A good choice: **pre-allocated ID ranges** per app server (each server takes a block of 10,000 IDs from a counter service), encoded with an obfuscating bijection → no coordination per request, no collisions, unguessable codes. Custom aliases: check uniqueness with an insert constraint.

### High-level design

```text
                       ┌───────── CDN / edge (caches hot redirects for ~minutes) ─────────┐
Clients ── GET /{code}─►                                                                     │
                       └──────────────────────┬───────────────────────────────────────────┘
                                              ▼
                                   Redirect service (stateless)
                                     │ 1. Redis cache (code → long URL)
                                     │ 2. on miss: DB read (replica) → populate cache
                                     │ 3. emit click event (async, non-blocking)
                                     ▼
                                Kafka "clicks" ──► stream aggregator ──► analytics DB (ClickHouse)

Clients ── POST /api/urls ──► API service ──► validate URL (scheme, length, malware/phishing check)
                                         ──► allocate code ──► DB primary ──► warm cache
```

### Deep dives

- **Read path speed**: cache hit ratio is very high (a small fraction of links gets most clicks). Edge caching or edge KV stores (Cloudflare Workers KV, DynamoDB global tables) for global latency.
- **Analytics without slowing redirects**: never write to a database synchronously on redirect; publish an event (or log line) asynchronously; aggregate in streams; approximate unique visitors with **HyperLogLog**.
- **Abuse**: shorteners are used for phishing and malware. Check URLs against threat lists (Google Safe Browsing), rate-limit creation per user/IP, allow reporting, interstitial warnings for suspicious links.
- **Expiry**: TTL in cache; lazy expiry check on read; periodic cleanup job.
- **Availability**: redirect path has no dependency on the write path, the counter service, or analytics. Database replicas across AZs; cache in front.

---

!!! challenge "Checkpoint: key generation"
    Compare three ways to generate short codes: hashing the long URL and taking 7 characters, a global counter encoded in base62, and pre-generated random keys. For each, write the collision behaviour and the scaling bottleneck. You are ready to continue if you can defend one choice for 100 million new URLs per month.

## Part 2: Design a Notification System

### Requirements

**Functional:** other services send notifications to users through channels — **push** (iOS/Android/web), **email**, **SMS**, **in-app**; user preferences (opt-outs per channel/category, quiet hours); templates with localization; scheduling; delivery tracking.

**Non-functional:** 10M+ notifications/day with spikes (marketing campaigns: 50M in an hour); transactional notifications (OTP, payment receipts) delivered within seconds and **prioritized over marketing**; no duplicates for the user; no lost transactional notifications; respect provider rate limits.

### High-level design

```text
 Producer services (orders, auth, marketing)
        │  POST /notify { userId, type, data, idempotencyKey, priority }
        ▼
 Notification API ──► validate, dedupe (idempotency key), store request
        │
        ▼
 Kafka "notifications" (partitioned by userId)
        │
        ▼
 Orchestrator/router workers:
   - load user preferences & contact info (cache)
   - apply rules: opt-outs, quiet hours, frequency caps, channel selection
   - render template (locale, personalization)
   - enqueue per channel with priority
        │
   ┌────┼───────────────┬───────────────┬──────────────┐
   ▼    ▼               ▼               ▼              ▼
 Push queue        Email queue      SMS queue     In-app store (DB + real-time push via WebSocket/SSE)
 (high/low)        (high/low)       (high/low)
   │                  │                │
 APNs / FCM /      SES / provider   SMS providers (with failover)
 Web Push
        │
 Delivery events (sent, delivered, opened, bounced, failed) ──► tracking DB, analytics, preference updates
```

### Deep dives

- **Priorities**: separate queues/topics for transactional vs marketing, with reserved worker capacity for transactional; marketing sends are throttled to provider limits and spread over time.
- **Idempotency and deduplication**: producers pass an idempotency key (e.g., `order-shipped:{orderId}`); the API stores keys for days; channel workers also record `(notificationId, channel)` sends to avoid duplicates on retries.
- **Retries and failover**: transient provider errors → retry with backoff; permanent errors (invalid token, hard bounce) → disable that address/token; SMS provider outage → fail over to a second provider.
- **User preferences**: a fast preference service (cached) checked **at send time**, not when the request was created (the user may have opted out meanwhile). Legal: unsubscribe links, consent records (GDPR, CAN-SPAM, India's TRAI DLT registration for SMS templates).
- **Rate limiting and fatigue**: frequency caps per user (e.g., max 3 marketing pushes/day); collapse similar notifications ("5 people liked your post").
- **Scheduling and time zones**: scheduled sends in a delayed queue or scheduler; "send at 9 AM local time" fans out per time zone.
- **Templates**: versioned, localized templates with variables; preview and test sends; safe escaping in HTML email.
- **In-app notifications**: stored per user (`notifications(user_id, id, type, payload, read_at, created_at)` partitioned by user); unread counts cached; delivered live via the real-time gateway when online.
- **Observability**: per-channel success rates, latency from request to delivery, queue lags; alert on transactional delivery SLO breaches.

## What comes next

URL shortening and notifications are mostly one-directional. The next case studies involve many users interacting in real time and huge read fan-out: a chat system and a social news feed. Chapter 7 designs their backends.

!!! summary "Chapter summary"
    - URL shortener: key-value access, collision-free unguessable codes (ID ranges + bijective encoding), aggressive caching at edge and Redis, asynchronous analytics, abuse prevention.
    - Notification system: API with idempotency → stream → routing with preferences and rules → per-channel prioritized queues → providers with retries and failover → delivery tracking.

!!! quiz "Quiz"
    1. With 7-character base62 codes and 100 million new URLs per month, how many years until you use 1% of the code space?
    2. Should a shortener return 301 or 302 if the company wants click analytics? Explain.
    3. Redirect traffic is 100,000 reads per second with 80% of clicks on 1% of links. What caching would you use, and where?
    4. A notification provider (SMS) is slow and starts timing out. How does the queue-based design protect the rest of the system?
    5. A user should receive at most 3 marketing notifications per day and none at night in their time zone. Where are these rules enforced and how?
