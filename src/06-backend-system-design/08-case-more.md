# Case Studies: Ride Hailing, Payments, Video Streaming, Search — and Practice Problems

## Where we are

Chapters 6 and 7 applied the framework to four systems. This chapter covers four more, each dominated by a different problem: ride hailing (location data and matching), payments (correctness and idempotency, Book 05, Chapter 3), video streaming (bandwidth, encoding and CDNs) and search typeahead (low-latency prefix lookups, the trie from Book 00, Chapter 12). It ends with practice problems to design on your own.

Ideas this chapter uses:

- **Geohash**: a way to encode latitude and longitude into a string, where nearby places share prefixes, used to find nearby drivers.
- **Double-entry ledger**: recording every money movement as matching debit and credit entries so balances can always be reconciled.
- **Adaptive bitrate streaming**: splitting video into short segments at several qualities, letting the player switch quality based on bandwidth.

## Part 1: Design a Ride-Hailing Service (like Uber/Ola)

### Requirements

**Functional:** riders request rides; nearby drivers are matched; live driver location on the map; trip lifecycle (requested → accepted → arriving → in progress → completed); pricing with surge; payments; ratings.

**Non-functional:** millions of drivers sending location every ~4 seconds; match within seconds; a driver must never be assigned two rides at once; high availability per city.

### Estimation

- 2M active drivers × 1 update / 4 s = **500,000 location writes/s** — far beyond what you want in a relational database row update per ping.

### Design

```text
 Driver app ──location every 4s──► Location gateway ──► Location service
                                                         - in-memory/Redis geo index of CURRENT positions
                                                           (Redis GEO, or H3/geohash cell → driver set)
                                                         - stream to Kafka for trip tracking/analytics
 Rider app ──request ride──► Ride service ──► Matching service:
                                               1. find candidate drivers in nearby cells (expanding rings)
                                               2. rank by ETA (routing engine), rating, vehicle type
                                               3. offer to best driver (with timeout), then next
                                               4. atomically assign: driver status AVAILABLE → ASSIGNED
                                                  (compare-and-set) — prevents double booking
                    Trip service: trip state machine in a durable DB; events to Kafka
                    Pricing service: base fare + surge (demand/supply per cell, recomputed every minute)
                    Payments: charge at trip end (pre-authorization at request)
```

**Geospatial indexing:** divide the map into cells (geohash strings, Google S2, Uber H3 hexagons). Nearby search = drivers in the rider's cell + neighboring cells. Store only the latest location in memory; historical traces go to a stream/cold storage.

**Partitioning by city/region** is natural: matching is local; each region can be an independent cell of the system.

**Live tracking to riders:** driver updates are pushed to the rider via WebSocket during the trip (through the gateway), throttled to what the UI needs.

## Part 2: Design a Payment System

### Requirements

**Functional:** accept payments for orders through external payment providers (cards, UPI, wallets); refunds; payouts to sellers; reconciliation; ledger of all money movements.

**Non-functional:** **correctness above all** — never double-charge, never lose a payment record; auditability; security and compliance (PCI DSS); availability matters but consistency matters more.

### Key principles

1. **Idempotency everywhere**: each payment attempt has an idempotency key; the same key is passed to the provider (all major providers support idempotency keys). Retries can never charge twice.
2. **Double-entry ledger**: every money movement is recorded as balanced entries (debits = credits) in an **append-only** ledger. Balances are derived from entries. Never update or delete ledger rows; corrections are new entries.
3. **State machine** for payments: `created → requires_action → processing → succeeded | failed | canceled`; refunds as separate objects.
4. **Asynchronous truth**: the provider's webhook (verified) is the authoritative confirmation; client redirects are only hints. Poll the provider for payments stuck in `processing`.
5. **Reconciliation**: daily (or continuous) comparison of your ledger with the provider's settlement reports and bank statements; mismatches raise alerts for investigation.
6. **Minimize PCI scope**: never touch raw card numbers; use the provider's hosted fields/tokenization.

### Design

```text
 Checkout ──► Payment service
               1. create payment (amount, currency, order_id, idempotency_key) in DB → status created
               2. call provider: create payment intent (same idempotency key) → client completes auth (3DS/UPI)
               3. provider webhook → verify signature → update status → write ledger entries
                  (in one DB transaction, with an outbox event "payment.succeeded")
               4. outbox relay → Kafka → Order service marks order paid; notifications
 Reconciliation job ──► provider reports ↔ ledger ↔ bank statements
 Ledger DB: PostgreSQL with serializable transactions for balance-affecting operations
```

```text
Example ledger entries for a ₹1,000 order with ₹30 fee:
  debit  provider_receivable   1000
  credit seller_payable          970
  credit platform_revenue         30
```

!!! challenge "Checkpoint: payment correctness"
    Write the sequence of a card payment from "Pay" click to order confirmed, including idempotency keys, the provider's webhook, ledger entries and what happens if the webhook is delayed 10 minutes. You are ready to continue if no failure in your sequence can charge twice or confirm an unpaid order.

## Part 3: Design a Video Streaming Platform (like YouTube/Netflix)

### Requirements

Upload videos; process into streamable formats; stream smoothly on any device and network; recommendations; view counts.

### Design

```text
 Upload: client → pre-signed multipart upload to object storage (resumable) → "uploaded" event
 Processing pipeline (async, parallel):
   - validate & scan → split into segments
   - transcode each segment into a bitrate ladder (240p…4K; H.264/H.265/AV1) in parallel workers
   - package for HLS/DASH (manifest + 2–6 s segments), thumbnails, captions
   - publish manifest → video becomes "ready"
 Delivery: CDN serves manifests and segments (popular content pre-positioned at edges/ISP caches)
 Player: adaptive bitrate (ABR) — picks the next segment's quality based on measured bandwidth and buffer
 Metadata DB, search index, recommendation system, view counting via event stream (deduplicated, approximate in real time)
```

Key ideas: **parallel transcoding** of segments (a DAG of tasks), **CDN egress is the main cost** (cache hit ratio and codecs like AV1 matter), **ABR** for smooth playback, and **eventually consistent counts**.

## Part 4: Design a Search / Typeahead Backend

- **Indexing pipeline:** source DB → CDC/events → indexer → search engine (Elasticsearch/OpenSearch, or Typesense/Meilisearch for smaller scales). Index is **eventually consistent** with the source.
- **Inverted index:** term → list of document IDs (postings); ranking with BM25 + business signals (popularity, freshness, personalization); increasingly **hybrid search** combining keyword (BM25) with vector similarity (embeddings) and re-ranking (Book 10).
- **Typeahead:** precomputed top-K completions per prefix (trie or edge n-grams), built offline from query logs, refreshed periodically; served from memory/Redis; CDN-cacheable for popular prefixes.
- **Sharding:** by document (each shard holds a subset of documents; queries scatter-gather) with replicas for read throughput.

## Part 5: Practice problems

For each, apply the framework: requirements, estimation, API, data model, high-level design, and 2–3 deep dives.

| Problem | Hard parts to discuss |
|---|---|
| **Distributed rate limiter** | Algorithms, central vs local counters, Redis Lua atomicity, multi-region, fail-open/closed |
| **Key-value store (like Dynamo)** | Consistent hashing, replication, quorums, vector clocks/conflicts, hinted handoff, anti-entropy (Merkle trees) |
| **Distributed cache** | Eviction (LRU/LFU), sharding, replication, hot keys, cache stampede |
| **Web crawler** | URL frontier with politeness per host, deduplication (Bloom filters, content hashes), robots.txt, distributed workers, freshness |
| **Ticket booking (like BookMyShow)** | Seat holds with expiry, preventing double booking (locks/conditional writes), flash-sale traffic, waiting rooms, payment timeouts |
| **Hotel / flight booking** | Inventory per date, overbooking policies, search caching, external supplier integration, sagas |
| **Food delivery (like Swiggy/Zomato)** | Restaurant search by location, order state machine, delivery partner assignment, live tracking, ETAs |
| **Google Docs backend** | OT/CRDT servers, document rooms, persistence of operations, presence, permissions |
| **Leaderboard / gaming** | Redis sorted sets, sharded leaderboards, top-K across shards, anti-cheat |
| **Metrics/monitoring system** | Time-series ingestion at high write rates, downsampling, retention, alert evaluation |
| **Distributed job scheduler (cron at scale)** | Exactly-once-ish execution, leader election, time zones, retries, sharding schedules |
| **Online code judge (like LeetCode)** | Sandboxed execution (containers/gVisor/Firecracker), queues, resource limits, result fan-out |
| **Stock exchange / order matching** | Single-threaded matching engine per symbol, sequencing, ultra-low latency, event sourcing, market data fan-out |
| **Digital wallet** | Ledger, idempotency, consistency, fraud checks, reconciliation |
| **LLM chat service (like ChatGPT)** | GPU capacity, request queuing and batching, streaming responses, conversation storage, rate limits per tier, safety filtering (Book 10) |

!!! tip "How to study system design effectively"
    1. Learn the building blocks (Chapters 2–5) until you can explain each without notes.
    2. Do each practice problem on paper in 45 minutes, then compare with published engineering blogs from companies that built similar systems (many publish detailed architecture posts).
    3. Practice out loud with a friend acting as interviewer, who keeps asking "what if this fails?" and "what if traffic is 10× higher?".
    4. Read *Designing Data-Intensive Applications* (Martin Kleppmann) — the best single book on these foundations.

## What comes next

Book 06 is complete: you can design backend systems at scale. Designs make systems possible; performance work makes them fast and efficient in practice. Book 07 goes into backend performance: profiling, databases, I/O, observability, load testing and tail latency, with measurements.

!!! summary "Book 06 summary"
    You can design backend systems with a repeatable framework and estimates; scale with load balancers, stateless services, caches and CDNs; scale data with replication and partitioning while choosing consistency deliberately; decouple with queues, streams, outboxes and sagas; decide between monoliths and microservices; design for reliability with timeouts, retries, circuit breakers, bulkheads and safe deployments; and you have worked through real designs from URL shorteners to payments. Next: **Book 07 — Backend Performance and Optimization.**

!!! quiz "Quiz"
    1. 200,000 drivers send their location every 4 seconds. What is the write rate, and why are locations kept in memory (for example Redis geo) rather than written to a relational table each time?
    2. Why do payment systems use a ledger of immutable entries instead of updating a `balance` column?
    3. A 10-minute video is encoded at 5 qualities in 4-second segments. How many segment files are produced, and why does segmenting help both CDNs and adaptive playback?
    4. A typeahead service must answer in under 50 ms for 10 million search terms. Describe the data structure and what is precomputed.
    5. For the practice problem "design a rate limiter as a service", list the main design decisions you would discuss.
