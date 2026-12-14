# The System Design Framework and Back-of-the-Envelope Estimation

## Where we are

Book 05 built one backend service on one database: APIs, SQL, auth, caching, jobs and real-time. That design works up to a point. This book is about what changes when there are millions of users, terabytes of data and machines that fail: how to scale, partition data, communicate asynchronously and survive failures. It starts with a framework for design discussions and with estimation, because numbers decide which designs are even possible.

How this book is built:

- Chapter 1: the design framework and back-of-the-envelope estimation.
- Chapters 2–3: scaling stateless services and scaling data.
- Chapter 4: asynchronous systems, events and microservices.
- Chapter 5: reliability under failure.
- Chapters 6–8: case studies applying everything.

Ideas this chapter uses:

- **Latency numbers**: memory ~100 ns, SSD read ~16–100 µs, same-datacentre round trip ~0.5 ms, cross-continent round trip ~100–200 ms (Book 00, Chapter 2).
- **QPS**: queries (requests) per second; 1 million requests per day is about 12 per second on average.
- **Powers of ten for data**: 1 KB = 10³ bytes, 1 MB = 10⁶, 1 GB = 10⁹, 1 TB = 10¹², which makes estimates quick.

## The problem

"Design Twitter." "Design a URL shortener." "Design a payment system." These questions have no single right answer. What matters is whether you can turn a vague goal into a system that works at the required scale, explain the trade-offs, and find the hard parts. Real senior engineering work is the same: design documents, architecture reviews, scaling plans.

## First principle: every design is a set of trade-offs under constraints

There is no "best" architecture — only one that fits the **requirements** (what it must do), the **constraints** (scale, latency, cost, team, time) and the **trade-offs** you accept (consistency vs availability, simplicity vs flexibility, cost vs speed). A good designer makes these explicit.

## A framework for 45–60 minutes

| Step | Goal | Time |
|---|---|---|
| 1. **Requirements** | Functional (features) + non-functional (scale, latency, availability, consistency, durability) | 5–8 min |
| 2. **Estimation** | Traffic, storage, bandwidth → what scale really means | 3–5 min |
| 3. **API design** | Core endpoints/events | 3–5 min |
| 4. **Data model** | Entities, access patterns, database choice | 5 min |
| 5. **High-level design** | Boxes and arrows covering all functional requirements | 10 min |
| 6. **Deep dives** | The 2–3 hardest parts: scaling bottlenecks, consistency, failure modes | 15–20 min |
| 7. **Wrap-up** | Bottlenecks, monitoring, future evolution, trade-offs recap | 2–3 min |

### Non-functional requirements to clarify

- **Scale**: daily/monthly active users (DAU/MAU), requests per second, data size, growth.
- **Read/write ratio**: read-heavy (feeds, catalogs: 100:1) or write-heavy (logging, telemetry, chat)?
- **Latency**: p99 targets for key operations (e.g., feed load < 300 ms).
- **Availability**: 99.9% (~43 minutes downtime/month) vs 99.99% (~4.3 minutes/month).
- **Consistency**: must every read see the latest write (bank balance), or is eventual consistency OK (like counts)?
- **Durability**: can we ever lose data? (Payments: never. View counts: tolerable.)
- **Geography**: one region or global users?
- **Security/compliance**: PII, payments (PCI DSS), data residency (GDPR, India's DPDP Act).

## Back-of-the-envelope estimation

Estimation turns "huge scale" into numbers that drive decisions: Do we need sharding? How many servers? How much cache?

### Numbers to remember

| Quantity | Value |
|---|---|
| Seconds per day | 86,400 ≈ **10⁵** |
| Seconds per month | ≈ 2.6 × 10⁶ |
| 1 million requests/day | ≈ **12 requests/second** average |
| Peak traffic | usually 2–5× average (10× or more for events/sales) |
| 1 KB × 1 billion | 1 TB |
| Char (ASCII/UTF-8 English) | 1 byte; UUID 16 bytes (36 as text); timestamp 8 bytes |

Latency numbers (orders of magnitude, from Book 00): memory reference ~100 ns; SSD random read ~100 µs; round trip within a data center ~0.5 ms; Redis GET ~0.2–1 ms over the network; a simple indexed PostgreSQL query ~1–5 ms; cross-continent round trip ~150 ms.

Rough capacity per unit (highly workload-dependent — use only as starting points):

| Component | Rough capacity |
|---|---|
| One stateless API instance (Node/Go) for simple JSON endpoints | 1,000–10,000+ req/s |
| One well-tuned PostgreSQL primary | thousands to tens of thousands of simple queries/s |
| One Redis instance | ~100,000+ simple ops/s |
| One Kafka partition | ~10+ MB/s writes |

### Worked example: a photo-sharing app

Assumptions: 100M DAU; each user views 50 photos and uploads 0.2 photos per day; average photo 500 KB (after compression), plus thumbnails ~50 KB total.

```text
Uploads/day     = 100M × 0.2              = 20M photos/day
Upload rate     = 20M / 10⁵ s             ≈ 200 uploads/s (peak ~1,000/s)
Views/day       = 100M × 50               = 5B views/day
View rate       = 5B / 10⁵                ≈ 50,000 photo reads/s (peak ~150,000/s)
Read:write      ≈ 250:1                   → read-heavy → caching + CDN essential
Storage/day     = 20M × 550 KB            ≈ 11 TB/day
Storage/year    ≈ 4 PB (+ replication ×3) → object storage, not a database
Metadata/photo  ≈ 500 bytes → 20M × 500 B = 10 GB/day → ~3.6 TB/year → database needs partitioning eventually
Egress          ≈ 50,000/s × ~200 KB (mixed sizes) ≈ 10 GB/s → must be served by a CDN
```

Conclusions you can now state: images in object storage behind a CDN; metadata in a database that will need sharding within a year or two; heavy caching of feeds; upload path asynchronous for processing.

!!! tip "Estimation is for decisions, not precision"
    Round aggressively (powers of 10). Say your assumptions out loud. The goal is to know whether something is 10 requests/second or 100,000 requests/second, because those need completely different designs.

!!! challenge "Checkpoint: estimate a real system"
    Estimate for a photo-sharing app with 50 million daily active users, each viewing 100 photos and uploading 0.1 photos a day (2 MB per photo): average and peak read QPS (peak = 3× average), upload QPS, and new storage per day and per year. You are ready to continue if your numbers are within a factor of two of the answer key and you showed each step.

## Reading and drawing architecture diagrams

Standard building blocks you will place in diagrams:

```text
 Clients ──► DNS ──► CDN ──► Load balancer ──► API servers (stateless, autoscaled)
                                                   │        │          │
                                               Cache    Database   Queue/stream ──► Workers
                                              (Redis)   (primary +   (SQS/Kafka)     │
                                                         replicas)                   ▼
                                                   │                          Object storage,
                                               Search index                   notifications,
                                                                              analytics
```

Keep diagrams simple: label arrows with what flows (request, event, replication), and number the steps of key flows (write path, read path).

## The most common deep-dive topics

1. **Scaling reads**: caching, replicas, CDNs, denormalized read models.
2. **Scaling writes**: sharding/partitioning, queues to absorb bursts, batching.
3. **Hot spots**: celebrity users, viral content, hot partitions.
4. **Consistency**: what happens on concurrent updates, failures in the middle of multi-step operations.
5. **Failure modes**: a database fails over, a region goes down, a dependency is slow.
6. **Data growth**: archival, retention, tiered storage.

## What comes next

Estimates show that one server cannot carry large traffic. Chapter 2 covers the building blocks for scaling the stateless part of a system: load balancers, horizontal scaling, caching, CDNs, rate limiting and API gateways.

!!! summary "Chapter summary"
    - System design = explicit trade-offs under requirements and constraints.
    - Framework: requirements → estimation → API → data model → high-level design → deep dives → wrap-up.
    - Clarify scale, read/write ratio, latency, availability, consistency, durability, geography, compliance.
    - Estimate with powers of ten: 1M/day ≈ 12/s; peak 2–5× (or more).
    - Use estimates to justify decisions (CDN, sharding, caching, async processing).

!!! exercise "Exercises"
    1. Estimate QPS, storage per year, and bandwidth for: a URL shortener with 100M new URLs/month and 10:1 read ratio.
    2. Estimate storage for a chat app with 50M DAU sending 40 messages/day at 100 bytes each, kept for 5 years.
    3. Explain availability: what does 99.95% mean in minutes of downtime per month?

!!! quiz "Quiz"
    1. A service gets 300 million requests a day with a peak of 5× average. What is the peak QPS? If one instance handles 800 requests per second at target utilisation, how many instances do you need, with one extra zone's worth of headroom across 3 zones?
    2. Each tweet is 300 bytes of text plus 1 KB of metadata. 500 million tweets a day: how much storage per year (before replication)? With 3 replicas?
    3. A database does 5,000 random reads per second, each needing one 4 KB page from SSD. Is the disk the bottleneck if the SSD does 100,000 IOPS? What if each read misses the cache and needs 4 page reads?
    4. Why should you clarify read/write ratio and consistency requirements before drawing anything?
    5. Name three deep-dive topics an interviewer is likely to push on for a "design a URL shortener" question.
