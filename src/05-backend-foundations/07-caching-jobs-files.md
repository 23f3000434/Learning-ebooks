# Caching with Redis, Background Jobs, Files, Email and Webhooks

## Where we are

Chapter 6 completed the core of a secure API. Production backends also need systems around that core: Redis caching to avoid repeated expensive work, background jobs for slow tasks, object storage for files, email delivery, and safe handling of incoming webhooks. Each builds on ideas you already know: caching (Book 04, Chapter 5), idempotency (Chapter 3) and DNS email records (Book 00, Chapter 5).

Ideas this chapter uses:

- **Redis**: an in-memory key-value store, very fast (sub-millisecond), used for caches, sessions, rate limits and queues.
- **Queue**: a list of work items that producers add and workers take, so slow work happens outside the request.
- **Object storage**: storage for files addressed by key over HTTP (such as Amazon S3), scaling to petabytes with no file system to manage.

## Part 1: Caching with Redis

### The problem

Some data is read far more often than it changes (product details, configuration, user profiles), and some computations are expensive (recommendations, aggregated counts). Hitting the database every time wastes capacity and adds latency.

### First principle: keep hot data in memory, close to the app

**Redis** (and its open-source fork **Valkey**) is an in-memory data store: microsecond operations, rich data structures, optional persistence. It is used for caching, sessions, rate limiting, queues, leaderboards, pub/sub and locks.

| Structure | Commands | Use for |
|---|---|---|
| String | `GET`, `SET key value EX 60`, `INCR` | Cached JSON, counters |
| Hash | `HSET`, `HGETALL` | Objects with fields |
| List | `LPUSH`, `RPOP`, `LRANGE` | Simple queues, recent items |
| Set | `SADD`, `SISMEMBER` | Unique members, tags |
| Sorted set | `ZADD`, `ZRANGE ... WITHSCORES` | Leaderboards, time-ordered feeds, rate limit windows |
| Stream | `XADD`, `XREADGROUP` | Event logs, consumer groups |

### Cache-aside (the most common pattern)

```typescript
import { Redis } from "ioredis";
const redis = new Redis(process.env.REDIS_URL!);

export async function getProduct(id: string) {
  const key = `product:v1:${id}`;
  const cached = await redis.get(key);
  if (cached) return JSON.parse(cached);                    // cache hit

  const product = await productRepo.findById(id);           // cache miss → database
  if (product) {
    await redis.set(key, JSON.stringify(product), "EX", 300 + Math.floor(Math.random() * 60));  // TTL + jitter
  }
  return product;
}

export async function updateProduct(id: string, data: ProductUpdate) {
  const product = await productRepo.update(id, data);
  await redis.del(`product:v1:${id}`);                      // invalidate after writing
  return product;
}
```

Other patterns: **write-through** (write to cache and DB together), **write-behind** (write to cache, flush to DB later — risky), **read-through** (the cache library loads on miss).

### Cache problems and fixes

| Problem | What happens | Fix |
|---|---|---|
| **Stale data** | Cache not updated after a write | Invalidate on write; short TTLs; versioned keys |
| **Cache stampede** (thundering herd) | A hot key expires; thousands of requests hit the DB at once | Request coalescing / single-flight lock; early probabilistic refresh; stale-while-revalidate |
| **Synchronized expiry** | Many keys set together expire together | Add random jitter to TTLs |
| **Cache penetration** | Requests for non-existent keys always miss | Cache "not found" briefly; validate IDs; Bloom filter |
| **Memory full** | Evictions or errors | Set `maxmemory` and an eviction policy (`allkeys-lru`); TTL on everything |
| **Hot key** | One key gets most traffic | Local in-process cache layer; replicate the key |

!!! tip "Cache what is expensive and frequently read"
    Measure first. Caching adds complexity and consistency risk. Good candidates: rarely changing reference data, expensive aggregates, external API responses (respecting their terms), rendered fragments.

## Part 2: Background jobs and queues

### The problem

Some work should not happen inside the HTTP request: sending emails, generating PDFs, resizing images, calling slow third-party APIs, AI processing, data exports. Doing it inline makes users wait, ties up the server, and if the server crashes mid-way the work is lost.

### First principle: accept now, process later, reliably

Put a **job** on a **queue**; **workers** (separate processes) take jobs and process them, with retries.

```text
API request ──► enqueue job ──► 202 Accepted (or 201 with status "processing")
                    │
                    ▼
               Queue (Redis/BullMQ, SQS, RabbitMQ, Postgres)
                    │
        ┌───────────┼───────────┐
        ▼           ▼           ▼
     Worker 1    Worker 2    Worker 3   ── retries with backoff ──► dead-letter queue after N failures
```

```typescript
// queue.ts — BullMQ (Redis-based)
import { Queue, Worker } from "bullmq";
const connection = { url: process.env.REDIS_URL! };

export const emailQueue = new Queue("email", { connection });

// in the API
await emailQueue.add("order-confirmation", { orderId }, {
  jobId: `order-confirmation:${orderId}`,            // dedupe: same job id is not added twice
  attempts: 5,
  backoff: { type: "exponential", delay: 10_000 },
  removeOnComplete: 1000,
});

// worker.ts — a separate process
new Worker("email", async (job) => {
  const order = await orderRepo.findWithUser(job.data.orderId);
  await emailService.send({ to: order.user.email, template: "order-confirmation", data: order });
}, { connection, concurrency: 10 });
```

Queue options: **BullMQ** (Redis), **pg-boss** / **Graphile Worker** (PostgreSQL — no extra infrastructure), **AWS SQS**, **RabbitMQ**, **Google Pub/Sub**; durable workflow engines (**Temporal**, **Inngest**, **Trigger.dev**, AWS Step Functions) for multi-step processes with long waits.

### Job design rules

1. **Idempotent jobs**: a job may run more than once (retries, crashes after completion before acknowledgment). Make repeated execution safe: check whether the email was already sent, use upserts, idempotency keys with external APIs.
2. **Small payloads**: pass IDs, not whole objects; load fresh data in the worker.
3. **Retries with exponential backoff**; distinguish permanent failures (bad data → don't retry) from transient ones (timeout → retry).
4. **Dead-letter queue** for jobs that fail repeatedly, with alerting.
5. **Timeouts** for each job.
6. **Visibility**: dashboards of queue depth, processing time, failure rate.
7. **Graceful shutdown**: workers finish current jobs on SIGTERM.

### Scheduled jobs (cron)

Nightly reports, cleanups, subscription renewals. Use the queue's repeatable jobs or a scheduler — and ensure only **one** instance runs a given schedule (distributed lock or the queue's built-in deduplication), not one per server replica.

### The dual-write problem (preview)

"Save the order in the database **and** publish a job" — if the process crashes between the two, they disagree. The **transactional outbox** pattern solves it: insert the job/event into an `outbox` table **in the same database transaction**, and a relay process publishes it. Book 06 covers this.

!!! challenge "Checkpoint: cache-aside with invalidation"
    Add cache-aside caching to a "get product" endpoint with Redis: read from cache, on miss read from the database and store with a TTL, and delete the key when the product is updated. You are ready to continue if an update is visible immediately on the next read and the database is not queried on repeated reads.

## Part 3: Files and object storage

Never store user uploads on the application server's disk (servers are stateless and replaceable). Use **object storage**: Amazon S3, Cloudflare R2, Google Cloud Storage, Azure Blob, or self-hosted MinIO.

### Direct uploads with pre-signed URLs

Uploading through your API server wastes its bandwidth and memory. Instead, let the client upload **directly** to storage with a short-lived signed URL:

```text
1. Client: POST /api/uploads { filename, contentType, size }
2. Server: validate (type allow-list, size limit, user quota), create upload record,
           return pre-signed PUT URL (valid ~5 min) for key "uploads/{userId}/{uuid}"
3. Client: PUT file directly to storage URL (with progress)
4. Client: POST /api/uploads/{id}/complete
5. Server: verify object exists and size/type; enqueue processing (virus scan, thumbnails, metadata strip)
```

```typescript
import { S3Client, PutObjectCommand } from "@aws-sdk/client-s3";
import { getSignedUrl } from "@aws-sdk/s3-request-presigner";

const s3 = new S3Client({ region: "ap-south-1" });
const key = `uploads/${user.id}/${crypto.randomUUID()}`;
const url = await getSignedUrl(s3, new PutObjectCommand({
  Bucket: process.env.UPLOAD_BUCKET, Key: key, ContentType: contentType,
}), { expiresIn: 300 });
```

Security rules for uploads:

- Validate type by **content** (magic bytes), not only extension or the client's Content-Type.
- Enforce size limits; scan for malware for documents.
- **Never serve user uploads from your main domain** with executable types (HTML/SVG can run scripts → XSS). Serve from a separate domain/CDN with `Content-Disposition: attachment` where appropriate.
- Strip EXIF metadata (GPS location!) from photos.
- Keep buckets **private**; serve via signed GET URLs or a CDN with access control.

## Part 4: Sending email

- Use a provider (Amazon SES, Postmark, Resend, SendGrid, Mailgun) — not your own SMTP server.
- Configure **SPF, DKIM and DMARC** DNS records so emails are not marked as spam or spoofed.
- Separate **transactional** email (receipts, password resets) from **marketing** email (different streams/domains, unsubscribe links, consent).
- Send via background jobs; handle bounces and complaints via provider webhooks (stop sending to bouncing addresses).
- Templates with React Email or MJML; always include a plain-text version.

## Part 5: Receiving webhooks safely

```typescript
// Example: verifying an HMAC-signed webhook
import { createHmac, timingSafeEqual } from "node:crypto";

app.post("/webhooks/payments", async (c) => {
  const raw = await c.req.text();                                 // verify the RAW body, before JSON parsing
  const signature = c.req.header("X-Signature") ?? "";
  const timestamp = c.req.header("X-Timestamp") ?? "";
  if (Math.abs(Date.now() / 1000 - Number(timestamp)) > 300) return c.text("stale", 400);  // replay protection

  const expected = createHmac("sha256", process.env.WEBHOOK_SECRET!)
    .update(`${timestamp}.${raw}`).digest("hex");
  const valid = signature.length === expected.length &&
                timingSafeEqual(Buffer.from(signature), Buffer.from(expected));
  if (!valid) return c.text("invalid signature", 401);

  const event = JSON.parse(raw);
  const inserted = await db.webhookEvent.createIfNotExists({ id: event.id, payload: event }); // dedupe
  if (inserted) await webhookQueue.add("process", { eventId: event.id });
  return c.text("ok", 200);                                       // respond fast
});
```

Most providers (Stripe, Razorpay, GitHub) give SDK helpers for verification — use them.

## What comes next

All the communication so far is request–response: the client asks, the server answers. Many features need the server to push updates: chat, notifications, live dashboards. Chapter 8 covers polling, long polling, Server-Sent Events and WebSockets from the server side.

!!! summary "Chapter summary"
    - Redis for caching (cache-aside, TTL with jitter, invalidate on write), sessions, rate limits and more. Guard against stampedes and stale data.
    - Move slow work to background jobs with retries, backoff, idempotency, dead-letter queues and monitoring.
    - Store files in object storage; upload directly with pre-signed URLs; validate, scan, and serve safely.
    - Send email through providers with SPF/DKIM/DMARC, via jobs.
    - Webhooks: verify signatures on the raw body, check timestamps, deduplicate, respond fast, process async.

!!! exercise "Exercises"
    1. Add Redis cache-aside to `GET /products/:id` and measure latency with and without cache using `autocannon`.
    2. Simulate a cache stampede (expire a hot key under load) and fix it with a single-flight lock.
    3. Build an image upload flow with pre-signed URLs (MinIO locally) and a worker that creates thumbnails with `sharp`.
    4. Implement a webhook receiver with signature verification and deduplication, and test it with a script that sends signed payloads.

!!! quiz "Quiz"
    1. A popular cache key expires and 2,000 requests miss at once, all querying the database. What is this called and name two defences?
    2. A "send welcome email" job runs, sends the email, then crashes before marking itself done. It is retried. What happens, and how do you make it safe?
    3. Why should browsers upload large files directly to object storage with pre-signed URLs instead of through your API server?
    4. A webhook handler verifies the signature after parsing the JSON body and re-serialising it. Why does verification fail, and what is the fix?
    5. Why add random jitter to cache TTLs?
