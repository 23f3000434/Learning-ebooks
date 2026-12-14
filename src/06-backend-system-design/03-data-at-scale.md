# Data at Scale: Replication, Partitioning, Consistency and CAP

## Where we are

Chapter 2 scaled stateless servers. This chapter scales the stateful part: data. It covers keeping copies (replication), splitting data across machines (partitioning), what "consistent" can mean, the CAP and PACELC trade-offs, distributed transactions, consensus, unique ID generation and storage beyond databases. Book 21 and Book 22 go much deeper; this chapter gives the design-level view.

Ideas this chapter uses:

- **Transaction and ACID**: a group of changes that is atomic, consistent, isolated and durable (Book 05, Chapter 5).
- **Hash function**: maps a key to a number, used to decide which machine stores a key (Book 00, Chapter 3).
- **Network partition**: a failure where some machines cannot reach others, although each is still running.

## The problem

The database is usually the hardest part to scale. Application servers are stateless and easy to multiply; data is stateful, must stay correct, and must survive failures. This chapter covers the core techniques: **replication** (copies), **partitioning/sharding** (splitting), and the **consistency** trade-offs they create.

## Replication: keeping copies

### Why replicate

1. **Availability**: if one machine dies, another has the data.
2. **Read scaling**: spread reads across replicas.
3. **Latency**: place copies near users in other regions.
4. **Backups and analytics** without loading the primary.

### Leader–follower (primary–replica)

```text
            writes
 App ─────────────────► Primary ──(replication log / WAL)──► Replica 1
   \                                                    └──► Replica 2
    └──── reads (some) ──────────────────────────────────────► Replicas
```

- All writes go to the **primary**; replicas apply its change log.
- **Synchronous** replication: the primary waits for a replica to confirm → no data loss on failover, but higher write latency and stalls if the replica is slow.
- **Asynchronous** replication: the primary does not wait → fast, but the replica lags (milliseconds to seconds), and a failover can **lose** the last few writes.
- Common setup: one synchronous standby (in another availability zone) for durability, other replicas asynchronous for reads.

### Replication lag problems

| Problem | Example | Fix |
|---|---|---|
| **Read-your-own-writes** | User edits profile, page reloads from a lagging replica, shows the old name | Read from primary for a short time after the user's write, or for the user's own data; or track the write's log position and wait for the replica to catch up |
| **Monotonic reads** | Refreshing shows newer, then older data (different replicas) | Route each user to the same replica |
| **Consistent prefix** | Seeing an answer before its question | Keep causally related writes in the same partition |

### Failover

When the primary fails, a replica is **promoted**. Dangers: **split brain** (two nodes both think they are primary and accept writes) — prevented by consensus-based coordination (etcd, Patroni for PostgreSQL) and **fencing**. Managed databases (RDS, Cloud SQL, Aurora, Neon, Supabase) handle failover for you, typically in 30–120 seconds — your app must **retry** connections and tolerate brief errors.

### Multi-leader and leaderless

- **Multi-leader**: several nodes accept writes (e.g., one per region); conflicts must be resolved (last-write-wins, CRDTs, custom merges). Used for multi-region writes and offline clients.
- **Leaderless** (Dynamo-style: Cassandra, DynamoDB internals, Riak): clients write to several replicas; **quorums** decide success. With N replicas, write to W, read from R; if **W + R > N**, reads see the latest write (e.g., N=3, W=2, R=2).

## Partitioning (sharding): splitting data

### Why

When data or write volume exceeds one machine, split it across machines. Each **partition** (shard) holds a subset of the data and handles its share of the load.

### Partitioning strategies

| Strategy | How | Pros | Cons |
|---|---|---|---|
| **Range** | `user_id` A–M → shard 1, N–Z → shard 2; or by date | Efficient range queries | Hot spots (all new data in the latest range) |
| **Hash** | `shard = hash(key) mod N` | Even distribution | Range queries hit all shards; changing N moves almost all keys |
| **Consistent hashing** | Keys and nodes on a hash ring; key goes to the next node clockwise; virtual nodes for balance | Adding a node moves only ~1/N of keys | More complex |
| **Directory / lookup** | A service maps key → shard | Flexible rebalancing | Lookup service must be highly available |
| **Geographic / tenant** | By region or by customer | Data residency; isolation | Uneven tenant sizes |

### Choosing the partition key

The **partition key** decides everything. Choose one that:

1. Spreads load evenly (high cardinality, no dominant values).
2. Keeps data that is **queried together** on the same shard (e.g., all of a user's orders → partition by `user_id`).
3. Matches the most frequent access pattern.

Queries that do not include the partition key must **scatter-gather** across all shards (slow, expensive). Solutions: secondary indexes (local per shard or global), or a separate read model/search index.

### Hot partitions

A celebrity user, a viral post, or a flash-sale product can overload one shard. Mitigations: split hot keys (append a random suffix and aggregate on read), cache aggressively, special handling for known hot entities, rate limiting.

### The cost of sharding

Cross-shard transactions and joins become hard or impossible; resharding is operationally painful; every query must be shard-aware. **Delay sharding** as long as possible:

1. Optimize queries and indexes.
2. Scale up the machine.
3. Add read replicas and caching.
4. **Partition tables** within one database (PostgreSQL declarative partitioning by time — great for logs/events).
5. Split by **function** (separate databases per service/domain).
6. Then shard — or use a distributed SQL database that shards for you (**CockroachDB, YugabyteDB, Google Spanner, TiDB, Citus for PostgreSQL, Vitess/PlanetScale for MySQL**).

## Consistency models

| Model | Guarantee | Example |
|---|---|---|
| **Strong (linearizable)** | Every read sees the latest committed write, as if there is one copy | Bank balances, inventory reservation, unique usernames |
| **Sequential / causal** | Operations seen in an order respecting cause and effect | Comments appear after the post they reply to |
| **Read-your-writes** | A user always sees their own changes | Profile edits |
| **Eventual** | If writes stop, all copies converge eventually | Like counts, view counts, follower counts, search indexes |

Stronger consistency costs latency and availability (coordination between nodes). Use it **where correctness requires it**, eventual consistency everywhere else.

!!! challenge "Checkpoint: choose a shard key"
    For an orders table of a marketplace (buyers, sellers, products), compare three shard keys: `order_id`, `buyer_id`, `seller_id`. For each, list which common queries touch one shard and which must query all shards. You are ready to continue if you choose a key and can explain which query becomes expensive and how you would serve it.

## The CAP theorem (and PACELC)

In a distributed system, during a **network partition** (P) — nodes cannot talk to each other — you must choose:

- **Consistency (C)**: refuse some requests (return errors) to avoid returning stale/conflicting data, or
- **Availability (A)**: answer every request, possibly with stale data or conflicting writes.

Partitions are not optional in real networks, so the real choice is **C or A during a partition**:

- **CP** systems: etcd, ZooKeeper, Spanner, most SQL primaries with synchronous replication — correctness first.
- **AP** systems: Cassandra, DynamoDB (default reads), DNS, shopping carts that accept writes and merge later.

**PACELC** extends this: if **P**artition, choose **A** or **C**; **E**lse (normal operation), choose **L**atency or **C**onsistency. Even without failures, stronger consistency requires waiting for coordination (higher latency).

!!! simple "In simple words"
    When the network breaks, a system either says "sorry, try later" (consistent) or "here's my best guess" (available). Even when the network works, being perfectly up to date everywhere takes extra time.

## Distributed transactions

When one operation spans multiple databases or services (debit account A in service 1, credit B in service 2):

- **Two-phase commit (2PC)**: a coordinator asks all participants to prepare, then commit. Correct but blocking (if the coordinator dies, participants wait), slow, and rarely used across microservices.
- **Sagas**: a sequence of local transactions, each with a **compensating action** if a later step fails (cancel reservation, refund payment). Eventually consistent. Covered in the next chapter.
- **Avoid the need**: design service boundaries so that invariants that must be strongly consistent live inside one database.

## Consensus (brief)

Choosing a leader, agreeing on configuration, and distributed locks require **consensus** algorithms (**Raft**, **Paxos**). You rarely implement them; you use systems built on them (etcd, ZooKeeper, Consul, Kubernetes' control plane, CockroachDB). Know what they provide: a majority (quorum) of nodes must agree, so a 3-node cluster tolerates 1 failure, a 5-node cluster tolerates 2.

## Unique IDs at scale

Auto-increment IDs need a single coordinator. Alternatives:

| Approach | Notes |
|---|---|
| **UUIDv4** | Random, no coordination; poor index locality; 128 bits |
| **UUIDv7 / ULID** | Time-ordered + random: sortable, good index locality — the modern default |
| **Snowflake IDs** (64-bit: timestamp + machine ID + sequence) | Compact, sortable; needs machine ID assignment |
| **Database sequences with ranges** | Each server reserves blocks of IDs |

## Storage beyond the database

- **Object storage** (S3) for blobs: virtually unlimited, cheap, 11 nines durability; not for small frequent updates.
- **Data lakes / warehouses** (S3 + Parquet + Iceberg; BigQuery, Snowflake, ClickHouse) for analytics, fed by CDC or event streams — keep analytical queries off the production database.
- **Tiered storage and retention**: hot data on fast storage; old data archived (cold) or deleted per policy.

## What comes next

Replication and partitioning handle more data. Many operations also take too long, or involve too many services, to complete inside one request. Chapter 4 covers queues, event streams, reliable publishing, sagas and the decision between a monolith and microservices.

!!! summary "Chapter summary"
    - Replication gives availability, read scaling and locality; async replication brings lag and possible loss on failover.
    - Handle lag with read-your-writes routing; use managed failover and retry on connection errors.
    - Partition by a key that spreads load and co-locates data queried together; beware hot partitions and scatter-gather queries.
    - Delay sharding: optimize, scale up, replicate, cache, partition tables, split by domain, then shard or use distributed SQL.
    - Choose consistency per data type; CAP/PACELC frame the trade-offs.
    - Prefer sagas over distributed transactions; use time-ordered IDs (UUIDv7).

!!! exercise "Exercises"
    1. Choose a partition key for: a chat app's messages; an e-commerce orders table; a multi-tenant SaaS. Justify and list queries that become cross-shard.
    2. Simulate consistent hashing in code: place 4 nodes with 100 virtual nodes each on a ring, add a fifth node, measure how many of 100,000 keys move.
    3. For each feature of a social network (likes, posts, follows, DMs, usernames), choose strong or eventual consistency and explain.

!!! quiz "Quiz"
    1. A user updates their profile and immediately reloads; the page shows the old name. The app writes to a primary and reads from an asynchronous replica. Name the guarantee that is missing and two ways to provide it.
    2. With `hash(key) % N` across 4 shards, how many keys move when you add a fifth shard? With consistent hashing, roughly how many?
    3. During a network partition, a bank balance service must choose between rejecting writes or accepting them on both sides. Which is CP and which is AP, and which would you choose here?
    4. Why can't you use an auto-increment integer from one database as the order ID across 16 shards? Give two alternatives.
    5. Explain why two-phase commit is rarely used between microservices, and what replaces it.
