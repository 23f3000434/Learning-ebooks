# Case Studies: Chat System and Social News Feed (Backend)

## Where we are

Chapter 6 covered systems where one request causes a few writes or many deliveries. This chapter designs two systems with heavy real-time interaction and large fan-out: a chat system (persistent connections from Book 05, Chapter 8, message ordering, delivery and storage) and a social news feed (fan-out on write versus read, ranking and caching).

Ideas this chapter uses:

- **Persistent connection server**: a server holding many open WebSocket connections and routing messages to them through pub/sub (Book 05, Chapter 8).
- **Wide-column store**: a database such as Cassandra that stores rows partitioned by key and sorted within a partition, good for message history.
- **Fan-out on write vs read**: computing each follower's feed when a post is created, versus assembling the feed when a user opens it.

Book 03 designed the **clients** for these products. Here we design the **backends**.

## Part 1: Design a Chat System (like WhatsApp/Messenger)

### Requirements

**Functional:** 1:1 and group chats (up to ~1,000 members); text and media; delivery and read receipts; online presence and last seen; message history synced across a user's devices; push notifications when offline.

**Non-functional:** 500M DAU; ~40 messages/user/day; delivery latency < 500 ms when both users are online; messages never lost; per-conversation ordering; high availability.

### Estimation

- Messages/day: 500M × 40 = **20B/day** → ~230,000 messages/s average, peaks ~1M/s.
- Storage: 20B × ~200 bytes (with metadata) ≈ 4 TB/day ≈ 1.5 PB/year (before replication) → a horizontally scalable store, plus retention policies.
- Concurrent connections: maybe 100M+ persistent connections → many connection gateway servers (each handling ~100K–1M connections with an efficient stack).

### High-level design

```text
 Devices ══WebSocket/MQTT══► Connection gateways (stateful: hold sockets)
                                  │  register: user/device → gateway in Presence/Session store (Redis)
                                  ▼
                            Chat service (stateless)
                     1. validate & authorize sender is a member
                     2. assign server timestamp + per-conversation sequence number
                     3. persist message (Cassandra/ScyllaDB, partition = conversation_id)
                     4. ack to sender ("sent")
                     5. fan out to recipients:
                          online  → look up their gateways → push over socket
                          offline → push notification service (APNs/FCM)
                                  │
            Kafka (message events) ──► push notifications, search indexing, analytics, media processing
```

### Data model

```text
messages:   partition key conversation_id, clustering key seq (or time-ordered message_id)
            → "last 50 messages of conversation X" is one sequential read on one partition
conversations, members:        relational or wide-column store
user_inbox (per user):         conversation_id, last_message preview, unread_count (denormalized for chat list)
device_sync_state:             per device: last acknowledged seq per conversation
```

Very large/long conversations can create huge partitions → bucket the partition by time (`conversation_id, month`).

### Deep dives

**Message flow and delivery guarantees**

1. Client sends with a `clientMessageId` (UUID). Server dedupes by it → retries are safe.
2. Server persists **before** acking → "sent" means durable.
3. Recipients' devices ack receipt → "delivered"; read events → "read" (aggregated per conversation as "read up to seq N").
4. If a recipient device is offline, messages wait in storage; when it reconnects it syncs: "give me everything after seq N for each conversation".

**Ordering:** per-conversation sequence numbers assigned by a single writer per conversation (route a conversation's writes to one partition/leader, or use an atomic counter in the conversation row). Global ordering across conversations is unnecessary.

**Group chats:** fan-out on write to members' gateways for small groups. For very large groups/channels, write once and let members' clients pull (fan-out on read), to avoid 1,000+ deliveries per message.

**Presence:** gateways report connections/heartbeats to a presence store with TTLs; presence changes are published only to users who are interested (contacts with open chats), throttled — presence is high-volume, low-importance data; eventual consistency is fine.

**Connection gateways:** stateful; use consistent routing or a registry (user → gateway). On gateway failure, clients reconnect to another gateway and resync. Deploy gateways with connection draining.

**Multi-device:** every device is a separate endpoint with its own sync cursor; sent messages from one device are also delivered to the sender's other devices.

**Media:** clients upload to object storage via pre-signed URLs; messages carry media references; thumbnails generated asynchronously; CDN delivery.

**End-to-end encryption (E2EE):** with the Signal protocol, the server stores only ciphertext and routes it; it cannot read, search or moderate content server-side. Key distribution (identity keys, prekeys) is a server function; group encryption uses sender keys. This changes features (server-side search impossible, backups must be client-encrypted).

---

!!! challenge "Checkpoint: message storage"
    Design the message table for a chat system: partition key, sort key and columns, and the queries for "latest 50 messages in a conversation" and "messages after sequence 1,042". You are ready to continue if both queries read one partition in order without scanning.

## Part 2: Design a Social News Feed (like Twitter/X or Instagram)

### Requirements

**Functional:** users follow others; post (text, media); home timeline shows posts from followed accounts, ranked or reverse-chronological; likes/comments counts.

**Non-functional:** 300M DAU; timeline load p99 < 300 ms; read-heavy (each user loads the feed ~10×/day, posts ~0.5×/day); some accounts have 100M+ followers; eventual consistency acceptable (a new post may take seconds to appear).

### Estimation

- Posts: 300M × 0.5 = 150M/day ≈ 1,700/s (peaks ~10K/s).
- Timeline reads: 300M × 10 = 3B/day ≈ 35,000/s (peaks ~150K/s).
- Read:write ≈ 20:1 for timelines, and each post may reach thousands of followers.

### The core decision: fan-out on write vs fan-out on read

**Fan-out on write (push):** when a user posts, insert the post ID into each follower's precomputed timeline (a Redis list/sorted set per user).

- ✅ Timeline reads are a single fast lookup.
- ❌ A celebrity with 100M followers creates 100M writes per post (the "celebrity problem"); wasted work for inactive followers.

**Fan-out on read (pull):** at read time, fetch recent posts of everyone the user follows and merge.

- ✅ Cheap writes; no wasted work.
- ❌ Slow reads for users following thousands of accounts.

**Hybrid (what large systems do):**

- Normal accounts: fan-out on write into followers' cached timelines (only for **active** followers).
- Celebrities (> N followers): **not** fanned out; their recent posts are fetched at read time and merged in.
- Inactive users: timelines rebuilt on demand when they return.

### High-level design

```text
 POST /posts ──► Post service ──► Posts DB (sharded by post_id / author) + media to object storage/CDN
                       │
                       └─► Kafka "post.created"
                                  │
                         Fan-out workers ──► Social graph service (followers of author, sharded by user)
                                  │       └─► for each active follower (non-celebrity author):
                                  │              ZADD timeline:{followerId} score=time postId  (trim to ~800)
                                  ▼
 GET /timeline ──► Timeline service
                     1. read timeline:{userId} from Redis (post IDs)
                     2. merge recent posts from followed celebrities (cached per celebrity)
                     3. rank (optional: ranking service with features/ML)
                     4. hydrate: batch-fetch post objects + authors + counts (caches)
                     5. filter: deleted, blocked, muted
                     6. return page + cursor
```

### Deep dives

- **Social graph storage:** `follows(follower_id, followee_id)` with two access patterns (followers of X, following of Y) → store both directions, each sharded by the first ID.
- **Counts (likes, followers):** eventually consistent counters; write increments to a stream, aggregate; shard hot counters; cache.
- **Ranking:** candidate generation (followed posts + recommendations) → feature lookup → ML scoring → diversity/business rules. Precompute candidates; score at read time within the latency budget.
- **Pagination:** cursor based on (score, postId).
- **Deletes and privacy:** deleted posts are filtered at hydration time (timeline caches may still contain the IDs); blocked users filtered.
- **Media:** CDN; multiple renditions; adaptive video.
- **Hot posts:** viral posts' objects and counts cached in multiple replicas / local caches.
- **Cache memory:** 300M users × 800 IDs × 8 bytes ≈ 2 TB → Redis cluster; keep timelines only for active users (e.g., active in the last 30 days).

## What comes next

The final case-study chapter covers four more systems with different dominant problems: geospatial matching (ride hailing), correctness (payments), bandwidth (video) and low-latency search, followed by practice problems.

!!! summary "Chapter summary"
    - Chat: persistent connections on stateful gateways; stateless chat service persists before ack; per-conversation sequence numbers; dedupe by client ID; sync by cursor; presence as cheap ephemeral data; fan-out strategy depends on group size; E2EE changes server capabilities.
    - Feed: hybrid fan-out (push for normal accounts, pull for celebrities), Redis timelines of post IDs, hydration from caches, ranking pipeline, eventual consistency for counts.

!!! quiz "Quiz"
    1. A celebrity with 50 million followers posts. Why is pure fan-out on write a problem, and what hybrid approach is used?
    2. How does a chat server know whether to deliver a message over a WebSocket or send a push notification?
    3. Messages in a group chat must appear in the same order for everyone. Where is the order decided?
    4. Estimate storage for a chat app with 100 million users sending 40 messages a day of 100 bytes each, for one year (before replication).
    5. Why is the feed usually cached per user as a list of post IDs rather than full posts?
