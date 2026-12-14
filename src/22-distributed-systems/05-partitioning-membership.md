# Partitioning, Rebalancing, Membership and Failure Detection

## Where we are

Chapter 4 coordinated work across services. This chapter covers splitting data across nodes: partitioning strategies (range, hash, consistent hashing), rebalancing, request routing, membership and failure detection (heartbeats, phi accrual, gossip), and load balancing across partitions and replicas, including hot keys. It deepens Book 06, Chapter 3, using consistent hashing from Book 20, Chapter 8.

Ideas this chapter uses:

- **Partition key**: the value that decides which partition holds a record (Book 21, Chapter 8).
- **Consistent hashing**: a mapping that moves few keys when nodes change (Book 20, Chapter 8).
- **Heartbeat**: a periodic message saying a node is alive.

## The problem

One node cannot hold 40 TB or serve 2 million requests per second. The data must be split across many nodes — and then every request must find the right node, nodes must be added and removed without downtime, hot keys must not overload one machine, and the cluster must notice failed nodes quickly without flagging healthy ones during a GC pause.

## First principle: split data by key so each node owns a subset, keep a shared, consistent map from keys to nodes, and move as little data as possible when the map changes

## Partitioning strategies

| Strategy | How | Range queries | Load balance | Examples |
|---|---|---|---|---|
| **Key range** | Contiguous sorted ranges of the key per partition | Efficient (one or few partitions) | Risk of hot ranges (e.g., current time, sequential IDs) | Bigtable/HBase regions, CockroachDB/TiKV ranges, Spanner splits, MongoDB range sharding |
| **Hash** | hash(key) decides the partition | Scatter to all partitions | Even, unless keys themselves are hot | Cassandra (token ring), DynamoDB, Redis Cluster (16,384 slots), MongoDB hashed sharding, Kafka (default partitioner) |
| Hash + range (compound) | Hash the first key part, sort by the rest | Range within one hashed key | Even across keys | Cassandra partition key + clustering columns, DynamoDB partition key + sort key |
| Directory / lookup | A metadata service maps each key or tenant to a shard | Depends | Fully controllable; can move individual tenants | Vitess (vindexes), many multi-tenant SaaS architectures, Slack/Notion-style "shard by workspace" |

### Hot spots

Even with good hashing, individual keys can be hot: a celebrity account, a viral product, a global counter. Techniques:

- **Key splitting / salting**: write `counter:{id}:{random 0..15}` and sum on read (or aggregate asynchronously).
- **Caching** hot reads in front (with request coalescing).
- **Write batching** for counters (accumulate in memory, flush periodically).
- Range-partitioned stores split hot ranges automatically (CockroachDB load-based splitting; DynamoDB adaptive capacity splits hot partitions).
- Avoid monotonic keys in range-partitioned stores (all inserts hit the last range); use hash-prefixed or random keys, or hash-sharded indexes.

### Secondary indexes on partitioned data

| Approach | How | Read | Write |
|---|---|---|---|
| **Local (document-partitioned)** | Each partition indexes its own data | Scatter/gather to all partitions | Local, cheap |
| **Global (term-partitioned)** | The index itself is partitioned by the indexed value | One partition | Cross-partition, usually asynchronous (DynamoDB GSIs) |

Elasticsearch, MongoDB and Cassandra secondary indexes are local; DynamoDB global secondary indexes are global and eventually consistent.

## Rebalancing

When nodes join or leave, partitions must move:

| Approach | How | Notes |
|---|---|---|
| `hash mod N` | Recompute | **Avoid**: changing N moves most keys (Book 20, Chapter 8) |
| **Fixed number of partitions** | Create many more partitions than nodes (e.g., 1,000 for 10 nodes); move whole partitions | Redis Cluster slots, Elasticsearch shards (fixed at index creation), Riak, Couchbase vBuckets (1,024) |
| **Dynamic splitting/merging** | Split ranges that grow too large or hot; merge small ones | HBase, CockroachDB, TiKV, MongoDB (chunks) |
| Proportional to nodes | Fixed partitions per node (Cassandra virtual nodes/tokens) | Adding a node takes ownership of random token ranges |
| Consistent hashing / rendezvous | Minimal movement | Caches, load balancers |

Operational concerns: moving data consumes network and disk I/O — throttle it; ensure reads/writes keep working during moves (copy, catch up with changes, then switch ownership atomically); avoid fully automatic rebalancing triggered by transient failures (it can cascade: a slow node triggers moves, which overload other nodes). Many systems let operators approve large rebalances.

## Request routing

How does a client find the node for a key?

1. **Any node forwards**: the client contacts any node, which forwards or redirects (Cassandra coordinators, Redis Cluster `MOVED`/`ASK` redirections).
2. **Routing tier**: a proxy knows the map (Vitess VTGate, MongoDB `mongos`, Envoy/Twemproxy for caches).
3. **Smart clients**: clients cache the partition map and connect directly (Kafka clients fetch metadata; Redis Cluster clients cache slot maps; DynamoDB's request router is server-side).

The map itself must be stored consistently: ZooKeeper/etcd, a Raft-based metadata service (Kafka KRaft controllers, CockroachDB's meta ranges, MongoDB config servers), or gossip (Cassandra token ownership).

!!! challenge "Checkpoint: simulate rebalancing"
    Write a script that assigns 1 million keys to 10 nodes with `hash mod N` and with consistent hashing (100 virtual nodes each), then adds an 11th node and counts moved keys. You are ready to continue if `mod N` moves about 90% of keys, consistent hashing about 9%, and you can explain how virtual nodes improve balance.

## Membership and failure detection

Every cluster needs to know who is a member and who is alive.

### Heartbeats and timeouts

The simplest detector: nodes send heartbeats; a node is suspected after missing heartbeats for T seconds. Choosing T:

- Too short → false positives during GC pauses, CPU throttling, network blips → unnecessary failovers and rebalancing (often worse than the original problem).
- Too long → slow reaction to real failures.

**Phi accrual failure detector** (used by Cassandra and Akka): instead of a binary timeout, compute a suspicion level φ from the observed distribution of heartbeat inter-arrival times; φ = 8 means roughly a 10⁻⁸ probability that the delay is normal. It adapts to each link's actual behaviour.

### Gossip protocols

In large clusters (hundreds to thousands of nodes), all-to-all heartbeats cost O(N²) messages. **Gossip**: each node periodically exchanges state with a few random peers; information spreads in O(log N) rounds, like epidemics. Used by Cassandra (cluster state, schema versions), Consul/Serf (membership), Redis Cluster (node states), and Amazon's S3 internals.

**SWIM** (Scalable Weakly-consistent Infection-style Membership) separates failure detection from dissemination:

1. Each period, node A pings a random node B.
2. If B does not answer, A asks k other nodes to ping B indirectly (avoiding false positives from a bad A–B link).
3. If still no answer, B is marked **suspect** (not dead), giving it time to refute.
4. Membership updates piggyback on ping messages.

HashiCorp's **memberlist** (Consul, Nomad, Serf) implements SWIM with extensions (Lifeguard) that reduce false positives when the detecting node itself is slow.

### Who decides that a node is dead?

Failure detectors give **suspicion**, not certainty. Decisions with safety implications (promoting a new primary, reassigning a partition's ownership) must be made through consensus or leases (Chapter 3), and the old owner must be **fenced**. Kubernetes is a good example: a node that stops posting its Lease is marked `NotReady` after `node-monitor-grace-period` (40 s by default in older versions; 50 s in newer ones); pods are evicted after a further toleration (300 s by default for `not-ready`/`unreachable` taints) — deliberately slow, because killing and rescheduling stateful pods on a false positive can cause two copies of a workload to run.

## Load balancing between partitions and replicas

Within a replicated partition, reads can go to any replica. Strategies:

- **Least outstanding requests / power of two choices** (Book 19, Chapter 6) to avoid slow replicas.
- **Hedged requests**: send a request to one replica; if it has not answered within the p95 latency, send a second request to another replica and use whichever answers first. Google's "The Tail at Scale" reported that hedging after a short delay cut 99.9th-percentile latency dramatically (e.g., from 1,800 ms to 74 ms in one Bigtable benchmark) for only ~2% extra requests. Requires idempotent reads.
- **Tied requests**: send to two replicas, each told about the other; the first to start processing cancels the other.

## Scaling stateful services in practice

| Concern | Practice |
|---|---|
| Choosing the partition key | High cardinality, even access, and aligned with the most important queries (tenant ID in SaaS, user ID in consumer apps) |
| Cross-partition operations | Minimize; aggregate asynchronously; denormalize |
| Tenant isolation | Large tenants on dedicated shards; small tenants packed together; ability to move a tenant |
| Resharding | Plan from the start: logical shards (many more than physical) mapped to physical nodes so resharding moves logical shards |
| Observability | Per-partition metrics (request rate, latency, size) to find hot spots |

Real-world examples: Instagram mapped thousands of logical shards (PostgreSQL schemas) onto fewer physical servers, embedding the shard ID into 64-bit IDs (41 bits time + 13 bits logical shard + 10 bits sequence); Notion split its PostgreSQL database into 480 logical shards across 32 physical databases (later expanded) keyed by workspace; Discord partitions messages by channel and time bucket.

## What comes next

Partitioned systems need a way to move events between services in order and durably. Chapter 6 covers the log abstraction and Kafka: partitions, ordering, consumer groups, delivery semantics and stream processing.

!!! summary "Chapter summary"
    - Partition by key range (good for ranges, risk of hot spots), hash (even load, scatter for ranges), compound keys, or a directory (flexible placement).
    - Handle hot keys with salting, caching, batching and automatic splits; avoid monotonic keys in range-partitioned stores.
    - Local secondary indexes need scatter/gather reads; global ones need cross-partition, often asynchronous writes.
    - Rebalance with fixed many-partitions, dynamic splitting or consistent hashing — never mod N; throttle and gate large moves.
    - Route via any node, a routing tier, or smart clients; store the partition map consistently.
    - Failure detection gives suspicion: heartbeats, phi accrual, gossip and SWIM; safety decisions need consensus and fencing; Kubernetes deliberately waits minutes.
    - Hedged and tied requests cut tail latency; plan logical shards and tenant mobility from the start.

!!! exercise "Exercises"
    1. Simulate hash, range and consistent-hash partitioning of 10 million keys with Zipf-distributed access; measure load per node and keys moved when adding a node.
    2. Create a Redis Cluster with 3 masters, add a fourth and reshard slots with `redis-cli --cluster reshard`; observe `MOVED` redirections from a client.
    3. Implement a phi accrual failure detector and feed it heartbeat intervals with injected GC-like pauses; compare false positives with a fixed timeout.
    4. Implement hedged requests in a client that calls three replicas with random tail latency; measure p99 with and without hedging and the extra load.
    5. Design the shard key and ID format for a multi-tenant project-management SaaS expecting 100,000 tenants of very different sizes; describe how to move a large tenant.

!!! quiz "Quiz"
    1. When is range partitioning better than hash partitioning, and what risk does it carry?
    2. One celebrity user's key receives 30% of all traffic. Give two mitigations.
    3. Why do failure detectors use adaptive thresholds (phi accrual) instead of a fixed timeout?
    4. How do clients find which node owns a key? Name three approaches.
    5. Why should rebalancing be throttled or done gradually?
