# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## Failure Models, Networks and Time

**Checkpoint.** Timeouts should come from measured latency of the healthy system, plus retries with backoff and budgets.

1. It never arrived, it was processed but the reply was lost, or it is still in progress. Retries can cause duplicate effects unless the operation is idempotent.
2. Clocks drift and are corrected with jumps; skew of milliseconds or more means a later event can have an earlier timestamp.
3. If event a happened before b, then L(a) < L(b). They do not tell you whether two events were concurrent; vector clocks do.
4. Synchronisation has error; knowing the bound lets systems wait out the uncertainty (as Spanner does) to order transactions safely.
5. A partial failure where a node appears healthy to some checks but fails or is slow for real requests; failure detectors miss it, so traffic keeps going to it.

## Replication Models and Consistency Models

**Checkpoint.** Naming the observable anomaly turns abstract models into concrete behaviour.

1. R + W > N, such as W = 2 and R = 2. It can still fail with sloppy quorums, concurrent writes, clock-based conflict resolution, or failed writes that partially succeeded.
2. A user updates their profile, then reads from a lagging replica and sees the old value. Read from the leader for that user for a short time after writes, or track the write's position and wait for a replica to reach it.
3. Linearizability is about single objects in real time: once a write completes, every later read sees it. Serializability is about transactions appearing in some serial order, which need not match real time.
4. Concurrent writes are silently discarded, and clock skew can make an older write win.
5. During a partition (P) they choose availability (A) over consistency; else (E), in normal operation, they choose lower latency (L) over consistency, with tunable options for stronger reads.

## Consensus: Raft, Paxos, Leader Election, Leases and Fencing

**Checkpoint.** With 3 nodes, a majority is 2: losing one node keeps a majority, losing two does not.

1. A 4-node cluster tolerates one failure, the same as 3, but needs a larger majority; odd sizes give the most fault tolerance per node.
2. Voters reject candidates whose log is less up to date than their own, so any elected leader contains every committed entry.
3. The lock may have expired and been given to another process, so both write. A fencing token (an increasing number issued with each lock) lets storage reject writes with older tokens.
4. Each commit needs acknowledgement from a majority, so at least one cross-region round trip (tens to hundreds of milliseconds).
5. Consensus is subtle and full of edge cases (timing, partitions, restarts); use etcd, ZooKeeper, Consul or the database's locking, which are tested extensively.

## Distributed Transactions, Sagas and Workflow Engines

**Checkpoint.** Compensations are business actions (refund, cancel), so they can fail too and need their own retries.

1. Participants that voted yes must hold locks and wait; they cannot decide alone because the coordinator may have decided commit or abort.
2. Writing to the database and publishing an event cannot be atomic across two systems. Write the event into an outbox table in the same transaction, and a relay publishes it afterwards (at-least-once).
3. Intermediate states are visible to others: another request may see a reserved flight that is later cancelled, or read a balance before compensation (dirty reads across services).
4. Orchestration: the flow is explicit in one place, easier to understand and monitor. Choreography: no central coordinator, services stay decoupled.
5. The event history of each workflow (inputs, completed activity results, timers), so code can be replayed deterministically to recover state after a crash.

## Partitioning, Rebalancing, Membership and Failure Detection

**Checkpoint.** Virtual nodes give each physical node many small ranges, smoothing load and spreading moved keys across nodes.

1. When queries scan ranges (time ranges, alphabetical lists). Sequential keys such as timestamps concentrate writes on one partition (hot spot).
2. Split the hot key across several sub-keys (with a random suffix) and merge on read, or cache it heavily; for reads, replicate it to more nodes.
3. Network latency varies; an adaptive detector learns the normal heartbeat distribution and reports a suspicion level, balancing fast detection against false positives.
4. Any node forwards the request (gossip-based routing), a routing tier that knows the map, or partition-aware clients that fetch the map from a coordination service.
5. Moving data uses disk and network bandwidth that normal traffic needs; moving everything at once can overload the cluster and cause cascading failures.

## The Log: Kafka Internals, Delivery Semantics and Stream Processing

**Checkpoint.** Each partition is consumed by at most one consumer in a group, so consumers beyond the partition count sit idle.

1. Each partition is an independent log on possibly different brokers; there is no total order across them. Use the order ID as the message key so all its events go to the same partition.
2. A write is acknowledged only when at least 2 in-sync replicas have it. With one in sync, producers get errors (writes rejected) instead of risking data loss.
3. It is redelivered after restart (at-least-once). Make processing idempotent (deduplicate by key or offset) or commit offsets in the same transaction as the output.
4. Transactions make consume-process-produce within Kafka atomic. It does not cover external side effects (emails, payments, writes to other databases) unless they are idempotent or transactional with the offsets.
5. Watermarks estimate event-time progress; windows stay open for an allowed lateness, after which late events are dropped or sent to a side output, and updated results may be emitted.

## CRDTs, Local-First Software and Geo-Distributed Architecture

**Checkpoint.** Concurrent inserts at the same position are ordered deterministically by unique IDs, so all replicas choose the same order.

1. Each replica keeps a count per replica ID; increment only your own entry; merge takes the per-replica maximum; the value is the sum. One integer cannot be merged safely (adding double-counts, max loses increments).
2. Two replicas can each approve a withdrawal concurrently, and merging both breaks the invariant; it requires coordination (or escrow of allowed amounts per replica).
3. Unique IDs per character and tombstones for deletions, which grow with editing history. Libraries use run-length encoding, compact binary formats and garbage collection of tombstones when safe.
4. Single primary: simple and strongly consistent, but distant users pay cross-region latency on writes, and failover is needed if the region fails. Active-active: local writes and region-failure tolerance, but needs conflict resolution or partitioning of ownership, and more complexity.
5. Instant responses, offline work and user ownership of data; harder: sync conflicts, schema migrations across many devices, access control and large histories.

## Testing and Verifying Distributed Systems, and Learning from Outages

**Checkpoint.** Clients should treat timed-out writes as "unknown", since some may have succeeded.

1. Bugs need rare combinations of timing, message loss, crashes and concurrency, which normal test environments almost never produce.
2. All sources of nondeterminism (network, time, threads, disk) are simulated from a seed, so millions of fault scenarios run quickly and any failure can be replayed exactly.
3. It exhaustively checks a design's states for violations of specified properties (safety and liveness) up to a bound. It does not check that the implementation matches the model.
4. No acknowledged write is lost, reads are linearizable (or match the claimed model), and the system recovers availability after partitions heal; also no duplicated or phantom values.
5. Configuration changes and deploys (often global and fast). Staged rollouts, validation of configuration, canaries and fast rollback address it.
