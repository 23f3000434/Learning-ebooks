# Replication Models and Consistency Models

## Where we are

Chapter 1 showed that nodes and networks fail. This chapter covers keeping copies of data on several nodes: single-leader, multi-leader and leaderless replication, quorums, the range of consistency models from linearizable to eventual, CAP and PACELC, and conflict resolution. It extends Book 06, Chapter 3 and Book 21, Chapter 6.

Ideas this chapter uses:

- **Replica**: a copy of data on another node (Book 06, Chapter 3).
- **Replication lag**: how far a replica is behind the leader (Book 21, Chapter 6).
- **Quorum**: a minimum number of nodes that must respond for an operation to succeed.

## The problem

A user changes their display name, refreshes, and sees the old name. A shopping cart loses an item added on a phone while a laptop was offline. An inventory count differs between two regions. A distributed lock is granted to two clients at once. Each is a consistency question: what guarantees does a replicated system provide about which values reads can return? Engineers need precise names for these guarantees, because "eventually consistent" and "strongly consistent" hide very different behaviours.

## First principle: replication copies data to tolerate failures and scale reads; the consistency model is the contract that says which of the copies' values a read may return

## Three replication architectures

| Architecture | How writes flow | Examples | Strengths | Weaknesses |
|---|---|---|---|---|
| **Single-leader** | All writes go to one leader, which streams a log to followers | PostgreSQL, MySQL, MongoDB replica sets, Kafka partitions, Redis | Simple, no write conflicts, strong consistency on the leader | Leader is a bottleneck and a failover point; cross-region writes pay latency |
| **Multi-leader** | Several leaders accept writes and replicate to each other asynchronously | Multi-region MySQL/PostgreSQL setups (BDR/pgEdge), CouchDB, offline-first apps, collaborative editors | Local writes in every region; works offline | **Write conflicts** must be resolved |
| **Leaderless** | Clients write to and read from several replicas; quorums decide | Amazon Dynamo (paper), Cassandra, ScyllaDB, Riak | No failover, high availability | Weaker guarantees; conflict handling; repair processes |

### Replication lag and its anomalies

Asynchronous followers lag the leader by milliseconds normally and by seconds or minutes under load or failure. Users observe:

| Anomaly | Example | Guarantee that prevents it | Technique |
|---|---|---|---|
| Not reading your own write | Profile update not visible after refresh | **Read-your-writes** | Route the user's reads to the leader for a while after writes, or wait until the replica's position ≥ the write's LSN/timestamp |
| Time going backwards | Comment visible, then gone on the next refresh (different replica, further behind) | **Monotonic reads** | Pin each user to one replica (hash user ID), or track the last seen position |
| Answer before question | Reply visible before the message it replies to (different partitions) | **Consistent prefix** / causal | Write causally related data to the same partition, or track causal dependencies |

## Quorums in leaderless systems

With **N** replicas, writes wait for **W** acknowledgements and reads query **R** replicas. If **W + R > N**, every read quorum overlaps every write quorum, so at least one replica in the read set has the latest acknowledged write (reads pick the newest version by timestamp/version).

| N | W | R | Tolerates | Behaviour |
|---|---|---|---|---|
| 3 | 2 | 2 | 1 node down for reads and writes | Common default (`QUORUM` in Cassandra) |
| 3 | 3 | 1 | Writes fail if any node down; fast reads | Read-heavy |
| 3 | 1 | 3 | Fast writes; reads fail if any node down | Write-heavy (rare) |
| 3 | 1 | 1 | Max availability | No overlap: stale reads possible |

Quorums are **not** linearizability by themselves. Edge cases: concurrent writes with clock-based last-write-wins drop data; a write that succeeded on fewer than W replicas (reported as failed) may still be read later; sloppy quorums and hinted handoff (writing to substitute nodes during failures, Dynamo-style) break the overlap guarantee; replicas restored from backup may lose data. Cassandra's `QUORUM` reads with **read repair** (fixing stale replicas observed during reads) and Riak's vector clocks address some of these.

**Anti-entropy**: background processes compare replicas and repair differences. Comparing terabytes efficiently uses **Merkle trees** — replicas exchange hashes top-down and only descend into differing ranges (Cassandra `nodetool repair`, DynamoDB internally). Regular repair is mandatory in Cassandra; otherwise deleted data can reappear when tombstones expire before reaching all replicas ("zombie" data).

## Consistency models, from strongest to weakest

### Linearizability (atomic consistency)

The system behaves as if there were **one copy** of the data and every operation took effect **atomically at some instant between its start and its completion**. Once any client has seen a value, all later reads (in real time) see it or a newer value.

What requires linearizability:

- **Locks and leader election**: exactly one holder.
- **Uniqueness constraints**: two users must not both get username "asha".
- **Cross-channel timing**: a user uploads an image (write to storage) and a message queue tells a resizer to process it; the resizer must see the image.
- Account balances and inventory where overselling is unacceptable.

Implementations: single-leader with reads from the leader (and the leader verifying it is still leader — via a lease or a quorum check), consensus systems (etcd, ZooKeeper sync reads, Spanner, CockroachDB). Cost: every operation coordinates with a majority or the leader; unavailable on the minority side of a partition.

### Sequential consistency

All operations appear in **some** single total order consistent with each client's program order — but that order need not respect real time across clients. Weaker than linearizability; mostly relevant to CPU memory models (Book 23).

### Causal consistency

Operations that are causally related (A happened before B, e.g., B read A's write or the same client did A then B) are seen in that order by everyone; **concurrent** operations may be seen in different orders. This is the strongest model that remains **available during partitions**. It prevents "reply before question" and similar anomalies. Implementations track causal dependencies with version vectors or hybrid clocks (MongoDB causal consistency sessions, COPS research system, some CRDT systems).

### Session guarantees

Read-your-writes, monotonic reads, monotonic writes, writes-follow-reads — per client session. Azure Cosmos DB offers **Session** consistency as its default among five levels (Strong, Bounded Staleness, Session, Consistent Prefix, Eventual) — a practical sweet spot for user-facing apps.

### Eventual consistency

If writes stop, all replicas eventually converge. It says nothing about what reads return in the meantime, nor how conflicts are resolved — "eventual" without a defined convergence rule (LWW, CRDT merge, application merge) is not a complete specification.

### Isolation vs consistency

**Isolation levels** (serializable, snapshot — Book 21, Chapter 5) describe transactions over multiple objects; **consistency models** (linearizable, causal) describe single-object operations in replicated systems. **Strict serializability** combines both: serializable transactions whose order also respects real time — what Spanner (external consistency), CockroachDB (for most cases) and FoundationDB provide.

The **Jepsen** project (Kyle Kingsbury) tests real databases against these definitions and has found violations in many systems' claims (Chapter 8); its website's consistency map is a good reference for how the models relate.

!!! challenge "Checkpoint: classify guarantees"
    For five systems you use (for example PostgreSQL with async replicas, DynamoDB default reads, DynamoDB strongly consistent reads, Redis with a replica, a CDN cache), state the consistency model a client gets and what happens during a partition. You are ready to continue if each answer names a specific anomaly the client could observe (stale read, lost write, non-monotonic read).

## CAP and PACELC

**CAP**: when a network **P**artition occurs, a replicated system must choose between **C**onsistency (linearizability) and **A**vailability (every non-failed node answers every request).

- **CP** choice: the minority side refuses requests (or some requests) — etcd, ZooKeeper, Spanner, HBase, MongoDB with majority writes.
- **AP** choice: every side keeps answering, possibly with stale or conflicting data — Cassandra/Dynamo-style stores at low consistency levels, DNS, CDNs, offline-capable apps.

CAP is narrow: it only addresses linearizability, only total availability, and only during partitions. **PACELC** (Daniel Abadi) adds the more frequent trade-off: if Partition, choose Availability or Consistency; **Else** (normal operation), choose **Latency** or **Consistency**. Even without failures, strong consistency costs coordination latency (waiting for a quorum, possibly in other regions).

| System | P: A or C | E: L or C |
|---|---|---|
| DynamoDB (default eventually consistent reads), Cassandra (ONE/LOCAL_QUORUM) | A | L |
| Spanner, CockroachDB, etcd | C | C |
| MongoDB (majority read/write concern) | C | C |
| Cosmos DB | Configurable per request/account | Configurable |

The most useful practice: decide **per operation**. A social network can show slightly stale like counts (AP/L) but must enforce unique usernames and correct payment state (CP/C). Many systems mix stores or consistency settings accordingly.

## Conflict resolution in multi-leader and leaderless systems

When concurrent writes happen to the same data in different places:

| Strategy | How | Risk |
|---|---|---|
| Last-write-wins (LWW) | Keep the value with the highest timestamp | **Silently loses** concurrent writes; clock skew picks the wrong one |
| Keep siblings | Store all concurrent versions; the application merges on read (Riak, Dynamo's shopping cart) | Application complexity |
| Application-specific merge | E.g., union of cart items, max of counters, field-level merge | Must be carefully designed (deleted items reappearing in unions) |
| **CRDTs** | Data types with mathematically guaranteed convergent merges | Limited to supported types; metadata overhead (Chapter 7) |
| Avoid conflicts | Route all writes for a given record to one "home" region/leader | Higher latency for remote users of that record |

Conflict avoidance is the most common real-world approach: assign each user, tenant or entity a home region, and write there.

## Designing with consistency in mind: a checklist

1. List operations and decide the required guarantee for each (linearizable, read-your-writes, eventual).
2. For linearizable operations, use a single leader or consensus-backed store, and accept unavailability on partitions.
3. For user-facing reads from replicas, implement read-your-writes and monotonic reads with session tokens (LSNs or timestamps).
4. For multi-region writes, choose conflict avoidance (home regions), CRDTs, or explicit merges — never accidental LWW.
5. Document what happens during partitions and failovers (which side serves what), and test it (Chapter 8).

## What comes next

Strong consistency requires nodes to agree on the order of operations despite failures. Chapter 3 covers consensus algorithms that achieve this, and how to use them correctly through coordination services.

!!! summary "Chapter summary"
    - Single-leader, multi-leader and leaderless replication trade simplicity, write locality and availability against conflicts and guarantees.
    - Replication lag causes read-your-writes, monotonic read and consistent prefix anomalies; session techniques prevent them.
    - Quorums with W + R > N overlap but still have edge cases; read repair and Merkle-tree anti-entropy keep replicas converged.
    - Consistency models: linearizable > sequential > causal > session guarantees > eventual; isolation levels are a different axis; strict serializability combines both.
    - CAP covers partitions only; PACELC adds the latency vs consistency trade-off in normal operation; decide per operation.
    - Resolve conflicts with conflict avoidance, CRDTs, siblings or explicit merges — not blind last-write-wins.

!!! exercise "Exercises"
    1. Set up a PostgreSQL primary with an async replica, write a value and immediately read it from the replica in a loop; measure how often the read is stale, then implement LSN-based read-your-writes.
    2. With a 3-node Cassandra or ScyllaDB cluster, write with `ONE` and read with `ONE` while one node is down and restarted; observe stale reads, then repeat with `QUORUM`.
    3. Construct a history of reads and writes on a register and decide whether it is linearizable; then check it with Jepsen's Knossos or Porcupine (Go).
    4. Classify five operations of an e-commerce system by required consistency and justify each choice.
    5. Implement a shopping cart with two offline replicas using (a) LWW and (b) an add/remove set merge, and show a lost item in (a).

!!! quiz "Quiz"
    1. With N = 3 replicas, which read and write quorum sizes guarantee that a read sees the latest acknowledged write, and why can it still fail in practice?
    2. Give an example of a "read-your-writes" violation and a fix.
    3. What does linearizability require that serializability does not?
    4. Why is last-writer-wins conflict resolution dangerous?
    5. Explain PACELC for a system like DynamoDB or Cassandra.
