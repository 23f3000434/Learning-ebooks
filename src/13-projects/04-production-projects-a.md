# Production Projects (7–8): Real-Time and High-Scale

## Where we are

Chapter 3's projects were full-stack apps for modest traffic. These two projects add the hard parts of Books 05–07: Project 7 is a real-time chat with WebSockets, presence, ordering and reconnect (Book 05, Chapter 8; Book 03, Chapter 8), and Project 8 is a URL shortener designed for high read traffic with caching, rate limiting and analytics (Book 06, Chapter 6; Book 07).

Ideas this chapter uses:

- **Pub/sub fan-out across instances**: delivering messages to clients connected to other servers (Book 05, Chapter 8).
- **Cache hit ratio**: the fraction of reads served from cache, which decides database load (Book 06, Chapter 2).
- **Open-loop load testing**: testing at a fixed arrival rate to measure real latency (Book 07, Chapters 6–7).

## Project 7: Real-Time Chat with Presence

### Goal

A chat application with channels and direct messages, real-time delivery, typing indicators, online presence, read receipts and message history. Real-time systems force you to think about connections, ordering, delivery guarantees and horizontal scaling.

### You will learn

WebSockets, connection lifecycle and reconnection, fan-out with Redis pub/sub, message ordering and idempotency, cursor pagination, presence with TTLs, horizontal scaling of stateful servers, load testing WebSockets, optimistic UI.

### Scope

| MVP | Stretch |
|---|---|
| Workspaces, channels, direct messages | Threads and reactions |
| Real-time messages; history with infinite scroll | File and image uploads |
| Typing indicators; online presence | Unread counts and read receipts per channel |
| Reconnect and catch up on missed messages | Push notifications for offline users; search |

### Architecture

```text
browsers ──WebSocket──► load balancer (sticky not required) ──► chat servers (N instances)
                                                                    │        │
                                       Redis pub/sub (fan-out between servers)
                                       Redis (presence keys with TTL)
                                                                    │
                                                              PostgreSQL (messages, channels, members)
```

### The hard parts

**Send path with idempotency and ordering.** The client generates a `clientMessageId`; the server stores the message (unique on `(channel_id, client_message_id)` so retries do not duplicate), assigns a monotonically increasing per-channel `seq` (or uses a time-ordered ID), then publishes to Redis so every server can deliver to its connected members:

```typescript
async function handleSend(conn: Connection, msg: { channelId: string; clientMessageId: string; text: string }) {
  await assertMember(conn.userId, msg.channelId);                       // authorization per message
  const saved = await db.transaction(async (tx) => {
    const [{ seq }] = await tx.execute(sql`
      UPDATE channels SET last_seq = last_seq + 1 WHERE id = ${msg.channelId} RETURNING last_seq AS seq`);
    return tx.insert(messages).values({
      channelId: msg.channelId, seq, authorId: conn.userId,
      clientMessageId: msg.clientMessageId, text: msg.text,
    }).onConflictDoNothing().returning();    // a retried duplicate inserts nothing (and leaves a harmless gap in seq)
  });
  if (saved.length) await redis.publish(`channel:${msg.channelId}`, JSON.stringify(saved[0]));
  conn.send({ type: "ack", clientMessageId: msg.clientMessageId });
}
```

**Catch-up after reconnect**: the client remembers the last `seq` per channel; on reconnect it requests `seq > lastSeq`. Real-time delivery is "best effort"; the database is the source of truth.

**Presence**: each connection refreshes `presence:{userId}` with a 60-second TTL every 30 seconds; when the key expires, the user is offline. Publish changes only to users who can see them.

**Scaling**: any server can accept any connection because Redis fans messages out. Use heartbeats (ping/pong) to detect dead connections; drain connections gracefully on deploy; cap connections per server.

**Pagination**: history uses cursors (`WHERE channel_id = $1 AND seq < $cursor ORDER BY seq DESC LIMIT 50`), never offsets.

### Definition of done

Two server instances behind a load balancer, delivering between users connected to different instances; reconnect test that misses messages and catches up; k6 WebSocket test with 2,000 concurrent connections and measured delivery latency (p95); authorization tests (non-members cannot read or send).

### Talking points

Why the database is the source of truth; idempotent sends; fan-out across instances; presence with TTLs; what you measured under load.

---

!!! challenge "Checkpoint: chat across two instances"
    Run Project 7 with two server instances behind a load balancer and Redis pub/sub. Connect one client to each instance. You are ready to continue if messages flow both ways, killing one instance makes its client reconnect to the other without losing or duplicating messages, and presence updates correctly.

## Project 8: URL Shortener at Scale with Analytics

### Goal

The classic system-design interview question built for real: create short links, redirect with very low latency, and show click analytics — then prove it under load. You will practise the full performance loop from Book 07.

### You will learn

ID generation, read-heavy caching, CDN and edge, rate limiting, abuse prevention, asynchronous analytics pipelines, aggregation, load testing, capacity planning, observability with SLOs.

### Scope

| MVP | Stretch |
|---|---|
| Create short links (random code or custom alias); expiry | Edge redirects (Cloudflare Workers + KV) |
| Fast redirects (301/302) | QR codes; link-in-bio pages |
| Click analytics: totals, per day, referrer, country, device | Real-time dashboard via SSE |
| Accounts, API keys, rate limits; malicious-URL checks | ClickHouse for analytics at scale |

### Architecture

```text
             ┌──────── create (API, auth, rate limit) ──► PostgreSQL (links)
client ──────┤
             └──────── GET /{code} ──► redirect service ──► Redis cache (code → URL) ──miss──► PostgreSQL
                                             │
                                       click event ──► queue / stream (Redis Streams, SQS, Kafka)
                                                               │
                                                     analytics worker ──► aggregates table (or ClickHouse)
```

### The hard parts

**Code generation**: 7 random base62 characters give 62⁷ ≈ 3.5 trillion codes; insert with a unique constraint and retry on the rare collision. Alternatively, encode a sequence number (predictable — leaks volume) or use a pre-generated key pool. Write an ADR on your choice.

**Redirect path in a few milliseconds**: cache `code → url` in Redis (with negative caching for unknown codes to stop enumeration from hitting the database), keep the handler minimal, and **never block on analytics**:

```typescript
app.get("/:code", async (c) => {
  const code = c.req.param("code");
  let url = await redis.get(`l:${code}`);
  if (url === null) {
    const link = await db.query.links.findFirst({ where: eq(links.code, code) });
    url = link && (!link.expiresAt || link.expiresAt > new Date()) ? link.url : "";
    await redis.set(`l:${code}`, url, { EX: url ? 3600 : 60 });        // "" = negative cache
  }
  if (!url) return c.notFound();
  queueMicrotask(() => recordClick(code, c.req.raw).catch(logError));  // fire-and-forget to the stream
  return c.redirect(url, 302);   // 302 so browsers don't cache forever (keeps analytics accurate)
});
```

**Analytics pipeline**: the worker reads click events in batches, enriches them (country from IP via a GeoIP database, device from User-Agent), and upserts per-link per-day aggregates. Raw events go to cheap storage if you need them later. Discuss at-least-once delivery and how aggregates stay correct (idempotent batch IDs).

**Abuse**: rate limits per API key and IP; check URLs against a malicious-URL list (e.g., Google Safe Browsing) before creating; reports and takedown; never redirect to `javascript:` or `data:` URLs.

**Prove it**: set an SLO (99.9% of redirects < 50 ms server time), load test with k6 at increasing rates (1k → 5k → 10k req/s on modest hardware), find the bottleneck with profiling and metrics, fix, and repeat. Write a short capacity plan (Book 07, Chapter 6).

### Definition of done

Load test report with graphs; p95/p99 redirect latency; cache hit ratio; dashboard with RED metrics and SLO burn; rate limiting tests; ADRs for ID generation and analytics design.

### Talking points

Read/write ratio drives design; caching and negative caching; why analytics is async; 301 vs 302; what the load test revealed.

## What comes next

Chapter 5's projects add business and platform complexity: a multi-tenant SaaS with billing, and a production platform capstone on AWS with infrastructure as code, observability and disaster recovery.

!!! summary "Chapter summary"
    - Project 7: real-time delivery across multiple servers with idempotent sends, sequence numbers, catch-up, presence TTLs and load-tested WebSockets.
    - Project 8: a read-heavy service with caching, async analytics, abuse prevention, SLOs and a measured capacity plan.

!!! quiz "Quiz"
    1. In Project 7, how does a client detect that it missed messages while disconnected?
    2. In Project 8, redirects must be fast even when analytics storage is slow. How do you decouple them?
    3. What is a realistic target for Project 8's redirect latency at p99, and how do you verify it?
    4. How do you rate-limit link creation per user across multiple instances?
    5. Which numbers belong in these projects' READMEs?
