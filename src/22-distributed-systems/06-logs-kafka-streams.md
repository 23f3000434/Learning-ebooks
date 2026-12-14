# The Log: Kafka Internals, Delivery Semantics and Stream Processing

## Where we are

Chapter 5 covered partitioning. This chapter covers the log: an append-only sequence of events with offsets that many consumers read independently. It explains Kafka's architecture (brokers, partitions, replication, ISR), ordering, consumer groups and rebalancing, delivery semantics including exactly-once processing, compacted topics, and stream processing with windows and state. It connects the WAL of Book 21, Chapter 4 to messaging in Book 05, Chapter 7.

Ideas this chapter uses:

- **Offset**: the position of a record in a partition.
- **At-least-once delivery**: records may be redelivered, so consumers must be idempotent (Book 05, Chapter 7).
- **Event time vs processing time**: when an event happened versus when it is processed.

## The problem

Twenty services need to react to orders: billing, analytics, search indexing, fraud detection, email, the warehouse. Point-to-point calls from the order service to each create coupling and fragility. A **replicated, partitioned, append-only log** decouples producers from consumers, keeps history for replay, and orders events per key. Apache Kafka is the most widely used implementation; its design shows how distributed systems principles combine in one product.

## First principle: an append-only log with offsets lets many consumers read the same ordered events independently and at their own pace, and replication of that log makes it durable

## The log abstraction

```text
partition 0:  [0][1][2][3][4][5][6][7] ← producers append at the end
                        ↑              ↑
           consumer group "billing" at offset 3   "search" at offset 7
```

- Records are **immutable** and identified by (topic, partition, offset).
- Consumers track their own **offsets**; reading does not delete data. Retention is by time or size (e.g., 7 days), or **compaction** (keep the latest record per key).
- Different consumers can be at different positions, replay from the past, or start from the end.

The same abstraction underlies database WALs (Book 21), replicated state machines (Chapter 3), event sourcing, and CDC.

## Kafka architecture

| Component | Role |
|---|---|
| **Topic** | Named stream of records (`orders`) |
| **Partition** | Ordered log; the unit of parallelism, ordering and replication |
| **Broker** | Server storing partitions (as segment files on disk) |
| **Replica / leader / followers** | Each partition has a leader broker that handles reads and writes and followers that replicate it |
| **ISR (in-sync replicas)** | Replicas caught up with the leader within `replica.lag.time.max.ms` (30 s default) |
| **Controller (KRaft)** | Raft-based quorum managing metadata: topics, partitions, leaders, configurations (ZooKeeper was removed in Kafka 4.0) |
| **Producer** | Chooses a partition (by key hash, or round-robin/sticky without key) and sends batches |
| **Consumer group** | Consumers sharing work: each partition is assigned to exactly one consumer in the group |

### Storage

Each partition is a directory of **segment files** (default 1 GB) with an offset index and a time index. Writes are appends to the active segment; reads are mostly sequential. Kafka relies on the **OS page cache** rather than its own cache, and uses **zero-copy** (`sendfile`) to send data from page cache to sockets without copying through user space (Book 17). This is why a few brokers can sustain gigabytes per second: consumers that keep up read from memory, and the disk sees large sequential writes.

**Tiered storage** (Kafka 3.6+ GA in 3.9) moves older segments to object storage (S3), keeping brokers small while retaining long history. Several Kafka-compatible systems (Redpanda, WarpStream, AutoMQ, Confluent's Kora) rework the storage layer, some writing directly to object storage.

### Replication and durability

A produced record is **committed** when all current ISR members have it. Producer settings:

| `acks` | Producer waits for | Risk |
|---|---|---|
| `0` | Nothing | Loss on any failure |
| `1` | Leader written to its log (page cache) | Loss if the leader fails before followers copy it |
| `all` (`-1`, default since 3.0) | All ISR members | No loss of acknowledged records while at least `min.insync.replicas` remain |

Production configuration for important data: replication factor 3, `min.insync.replicas = 2`, `acks = all`, `unclean.leader.election.enable = false` (never elect an out-of-sync replica, which would lose committed data). With these, one broker can fail without unavailability or loss; if two of three replicas fail, the partition rejects writes (CP behaviour) rather than losing data.

Note that Kafka acknowledges after writing to the **page cache** of replicas, not after fsync; durability comes from replication across failure domains (racks/AZs via `broker.rack`), not from disk flushes. Simultaneous power loss of all replicas could lose recent data — the trade-off made for throughput.

## Ordering

Kafka guarantees order **within a partition** only. Records with the same key go to the same partition (default partitioner: murmur2 hash of the key mod partition count), so per-key ordering holds: all events for `order_9001` are in order.

Pitfalls:

- **Changing the partition count** changes key → partition mapping; per-key ordering breaks across the change. Choose partition counts with headroom (e.g., 2–3× expected consumer parallelism) up front.
- **Retries with multiple in-flight requests** could reorder records — unless the **idempotent producer** is enabled (default since Kafka 3.0), which preserves order with up to 5 in-flight requests per connection.
- A **hot key** (one huge customer) concentrates load in one partition and one consumer.

## Consumer groups and rebalancing

Partitions are assigned to consumers in a group; with 12 partitions and 4 consumers, each gets 3. More consumers than partitions leaves some idle — **partitions cap consumer parallelism**.

When consumers join, leave or crash (missed heartbeats, or not calling `poll()` within `max.poll.interval.ms`, default 5 minutes), the group **rebalances**. The classic "eager" protocol stopped all consumers during rebalances; **cooperative incremental rebalancing** and the new consumer group protocol (KIP-848, GA in Kafka 4.0, server-side assignment) move only affected partitions. Static membership (`group.instance.id`) avoids rebalances on quick restarts during deploys.

A consumer whose processing takes longer than `max.poll.interval.ms` is kicked out, its partitions reassigned, and its uncommitted work redone by another consumer — leading to duplicate processing loops. Keep per-poll work bounded (`max.poll.records`) or process asynchronously with careful offset management.

!!! challenge "Checkpoint: consumer group behaviour"
    Run Kafka (or Redpanda) locally, create a topic with 6 partitions, produce keyed messages, and start 1, then 3, then 7 consumers in one group. You are ready to continue if you can explain the partition assignment each time, why the 7th consumer is idle, and that messages with the same key stayed in order.

## Delivery semantics

Consumer offset commits decide semantics:

| Pattern | Semantics |
|---|---|
| Commit offset, then process | **At most once**: crash after commit loses the record |
| Process, then commit offset | **At least once**: crash after processing, before commit → reprocessed (duplicates) |
| Process and commit atomically | **Exactly once** (effect) |

At-least-once with **idempotent processing** is the standard choice (Chapter 4: inbox tables, upserts keyed by event ID, conditional updates).

### Kafka exactly-once semantics (EOS)

For read-process-write pipelines **within Kafka**:

1. **Idempotent producer**: each producer has an ID and per-partition sequence numbers; brokers discard duplicates from retries.
2. **Transactions**: a producer with a `transactional.id` writes output records to several partitions **and** the consumer's offsets in one atomic transaction (a transaction coordinator writes commit/abort markers).
3. Consumers with `isolation.level=read_committed` see only committed transactional records.

Kafka Streams enables this with `processing.guarantee=exactly_once_v2`. Effects outside Kafka (database writes, HTTP calls) are not covered — use idempotent sinks or the database as the source of truth for offsets (store offsets in the same database transaction as the results).

## Compacted topics and event-carried state

With `cleanup.policy=compact`, Kafka retains at least the latest record per key (a record with a null value — a **tombstone** — deletes the key after `delete.retention.ms`). A compacted topic is a durable, replayable table of current state: CDC topics of database tables, configuration, consumer offsets (Kafka's own `__consumer_offsets` is compacted), and Kafka Streams state store changelogs.

## Schemas and evolution

Events are contracts between teams. Use a schema format (Avro, Protobuf, JSON Schema) with a **schema registry** (Confluent, Apicurio, AWS Glue) that enforces compatibility rules:

| Compatibility | Allowed change | Safe deployment order |
|---|---|---|
| Backward | New schema can read old data (e.g., add optional field with default, remove field) | Upgrade consumers first |
| Forward | Old schema can read new data (e.g., add field, remove optional field) | Upgrade producers first |
| Full | Both | Any order |

Never reuse a field number in Protobuf or change a field's type incompatibly; add new optional fields; deprecate instead of deleting.

## Stream processing

Stream processors compute continuously over event streams: filters, enrichments, joins, windowed aggregations.

| Engine | Model |
|---|---|
| **Kafka Streams** | Library inside your service; state in local RocksDB stores backed by compacted changelog topics; scales with partitions |
| **Apache Flink** | Cluster; event-time processing, large state, exactly-once via distributed snapshots (Chandy–Lamport-style checkpoint barriers) |
| Spark Structured Streaming | Micro-batches (and continuous mode); integrates with Spark batch |
| ksqlDB, Flink SQL, RisingWave, Materialize | SQL over streams with incrementally maintained views |

### Time and windows

- **Event time** (when it happened, a timestamp in the record) vs **processing time** (when the processor sees it). Mobile apps upload events hours late; network delays reorder events.
- **Windows**: tumbling (fixed, non-overlapping: per minute), hopping/sliding (overlapping: last 5 minutes every minute), session (activity separated by gaps of inactivity).
- **Watermarks** declare "no more events older than T are expected"; windows close when the watermark passes their end. **Late events** beyond allowed lateness are dropped or sent to a side output.

```sql
-- Flink SQL: orders per country per minute, by event time, tolerating 30 s lateness
CREATE TABLE orders (
  order_id STRING, country STRING, total DECIMAL(10,2), ts TIMESTAMP(3),
  WATERMARK FOR ts AS ts - INTERVAL '30' SECOND
) WITH ('connector' = 'kafka', 'topic' = 'orders', 'format' = 'avro-confluent', ...);

SELECT window_start, country, COUNT(*) AS orders, SUM(total) AS revenue
FROM TABLE(TUMBLE(TABLE orders, DESCRIPTOR(ts), INTERVAL '1' MINUTE))
GROUP BY window_start, window_end, country;
```

### Stream–table duality and joins

A table is the latest value per key of a changelog stream; a stream is the sequence of changes to a table. Stream processors join streams with tables (enrich each order with the current customer record), streams with streams within time windows (match payment events with orders within 10 minutes), and maintain state for aggregates — all backed by fault-tolerant state (changelogs or checkpoints).

## Kafka versus queues

| Need | Kafka (log) | RabbitMQ / SQS (queue) |
|---|---|---|
| Many independent consumers of the same events | Natural (consumer groups) | Needs fan-out exchanges/topics (SNS → SQS) |
| Replay history | Yes (retention, compaction) | No (messages deleted on ack) |
| Per-key ordering | Per partition | FIFO queues (SQS FIFO by message group) |
| Per-message acknowledgement, delays, priorities, dead-lettering | Limited (offsets per partition); Kafka 4.0 adds **share groups** (queue semantics, KIP-932, early access) | Native |
| Throughput | Very high (GB/s per cluster) | High, lower per node |
| Operations | Partition planning, retention, rebalancing | Simpler for task queues |

Use a log for event streams, CDC, analytics pipelines and event-driven integration; use a queue for task distribution with per-message retries and delays.

## Operating Kafka: what to watch

| Metric | Meaning |
|---|---|
| **Consumer lag** (per group and partition) | Records not yet processed; the primary health signal (Burrow, Kafka Lag Exporter, or `kafka-consumer-groups --describe`) |
| Under-replicated partitions | Followers falling out of ISR — broker or disk trouble |
| Offline partitions | No leader: data unavailable |
| Request latency (produce/fetch p99) | Broker saturation |
| Disk usage and retention | Running out of disk stops brokers |
| Rebalance rate | Unstable consumers |

## What comes next

Logs and consensus give a single agreed order. Some applications cannot wait for agreement: offline apps, collaborative editors and multi-region writes. Chapter 7 covers CRDTs and geo-distributed designs that converge without coordination.

!!! summary "Chapter summary"
    - The append-only log with consumer-managed offsets decouples producers and consumers, enables replay, and unifies WALs, CDC and event streams.
    - Kafka partitions are replicated logs on brokers, managed by a KRaft controller quorum; segments, the page cache and zero-copy give high throughput; tiered storage moves history to object storage.
    - Durability: RF 3, `min.insync.replicas=2`, `acks=all`, no unclean leader election — CP behaviour per partition.
    - Order is per partition (per key); partition count changes break key mapping; idempotent producers keep order under retries.
    - Consumer groups cap parallelism at partition count; rebalances (now cooperative/server-side) and poll timeouts matter.
    - At-least-once + idempotent processing is standard; Kafka transactions give exactly-once within Kafka.
    - Compacted topics hold current state; schema registries enforce compatible evolution; stream processors handle event time, watermarks, windows and stateful joins.
    - Choose logs for streams and replay, queues for task distribution; monitor consumer lag and replication health.

!!! exercise "Exercises"
    1. Run a 3-broker Kafka cluster (KRaft) locally; create a topic with RF 3 and `min.insync.replicas=2`; kill brokers one at a time while producing with `acks=all` and observe behaviour.
    2. Produce keyed records, increase the partition count, and show which keys changed partitions.
    3. Write a consumer that processes then commits, crash it mid-batch, and count duplicates; then make processing idempotent with a database unique constraint.
    4. Build a Kafka Streams or Flink job computing per-minute revenue by country with event time and watermarks; send late events and observe handling.
    5. Configure a schema registry with backward compatibility and try three schema changes (add optional field, remove field, change type); record which are rejected.

!!! quiz "Quiz"
    1. Why does Kafka guarantee ordering only within a partition, and how do you keep all events for one order in sequence?
    2. What does `acks=all` with `min.insync.replicas=2` guarantee, and what happens if only one replica is in sync?
    3. A consumer processes a record, then crashes before committing its offset. What happens, and how do you avoid duplicate effects?
    4. What does Kafka's "exactly-once" actually cover, and what does it not?
    5. How does a windowed stream aggregation handle events that arrive late?
