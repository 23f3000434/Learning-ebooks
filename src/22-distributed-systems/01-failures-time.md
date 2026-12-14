# Failure Models, Networks and Time

## Where we are

Book 21 ended with replication and distributed SQL: one database spread over several machines. This book covers the general theory and practice behind that: systems whose parts run on different machines connected by an unreliable network. Book 06 introduced the practical patterns (replication, partitioning, sagas, resilience). This book explains why they are needed and where they break, starting with the basic facts: machines fail, networks lose and delay messages, and clocks disagree.

How this book is built:

- Chapter 1: failure models, networks and time.
- Chapter 2: replication and consistency models.
- Chapter 3: consensus (Raft, Paxos, leader election, leases, fencing).
- Chapter 4: distributed transactions, sagas and workflow engines.
- Chapter 5: partitioning, rebalancing, membership and failure detection.
- Chapter 6: the log (Kafka internals, delivery semantics, stream processing).
- Chapter 7: CRDTs, local-first software and geo-distribution.
- Chapter 8: testing and verifying distributed systems.

Ideas this chapter uses:

- **Network partition**: some nodes cannot reach others while all keep running (Book 06, Chapter 3).
- **Timeout**: giving up on a reply after a set time (Book 06, Chapter 5).
- **Clock skew**: the difference between two machines' clocks (Book 18, Chapter 4).

## The problem

A payment service calls a bank API; the request times out. Was the payment made? A leader node pauses for 40 seconds during garbage collection; the cluster elects a new leader; the old one wakes up and keeps writing. Two servers' clocks differ by 300 ms, and "last write wins" silently discards the newer value. None of these happen on one machine. Distributed systems are defined by **partial failure**: some parts work while others fail, and you often cannot tell which.

## First principle: a remote node that does not reply may be slow, dead, or unreachable — you cannot distinguish these, so designs must be correct under all three

## The fallacies of distributed computing

Peter Deutsch and colleagues at Sun listed assumptions that programmers new to distributed systems make — all false:

1. The network is reliable.
2. Latency is zero.
3. Bandwidth is infinite.
4. The network is secure.
5. Topology does not change.
6. There is one administrator.
7. Transport cost is zero.
8. The network is homogeneous.

Each has produced real outages: packet loss and partitions between data centers (1), N+1 call chains that are fine locally and take seconds cross-region (2), replication saturating links (3), unencrypted internal traffic (4), DNS and IP changes during failovers (5), cloud provider changes outside your control (6), egress bills (7), and mixed MTUs or middleboxes (8).

## What can fail

| Failure | Example | Detectable? |
|---|---|---|
| **Crash-stop** | Process killed, machine powered off | Eventually, by silence |
| **Crash-recovery** | Process restarts, possibly having lost in-memory state | Must persist critical state durably (Book 21, Chapter 4) |
| **Omission** | Messages lost (dropped packets, full queues) | Only via timeouts and retries |
| **Timing / performance** | GC pause, swapping, CPU throttling, noisy neighbour, slow disk | Looks like a crash from outside ("gray failure") |
| **Network partition** | Some nodes cannot reach others; each side is alive | Each side thinks the other failed |
| **Byzantine** | Nodes send wrong or malicious data (bugs, corruption, attackers) | Requires cryptographic or voting protocols |

Most data-center systems assume **crash-recovery with omission and timing failures, no Byzantine behaviour** (except via checksums against corruption). Blockchains and some aerospace systems tolerate Byzantine faults, at significant cost (BFT protocols need 3f + 1 nodes to tolerate f faulty ones).

**Gray failures** — partially working components — cause the hardest incidents: a node that passes health checks but serves 30% errors, a disk that is slow but not failed, a NIC dropping 2% of packets, a switch that drops only large packets. Microsoft's research on Azure found gray failures behind many major incidents. Defences: health checks that exercise real work, outlier detection based on actual request success and latency (Book 19, Chapter 6), and comparing a node's metrics with its peers.

## Network partitions are real

Partitions are not theoretical. Published studies (Bailis and Kingsbury's "The Network is Reliable", 2014) collected many cases: switch failures and misconfigurations, NIC driver bugs, cloud provider network events isolating availability zones, and GC pauses that look identical to partitions. In 2012, a GitHub network partition caused MySQL failover tooling to promote replicas while the old primary was still accepting writes, leading to data inconsistency.

A design must say what happens during a partition: which side keeps accepting writes (if any), and how state is reconciled afterwards.

!!! challenge "Checkpoint: timeouts from data"
    Measure the latency distribution of calls to one of your dependencies (or a local service with injected delays) and choose a timeout from the data (for example just above p99.9). You are ready to continue if you can explain what a too-short timeout causes (false failures and retry storms) and what a too-long one causes (stuck threads and slow failover).

## Timeouts and the two generals

When a request times out, possible states:

```text
client ──request──► server        (request lost: nothing happened)
client ──request──► server ✓       (processed, response lost: it DID happen)
client ──request──► server …       (still processing: it may happen later)
```

You cannot know which without asking again. The **two generals problem** proves that no protocol over an unreliable channel can guarantee that both sides agree on an outcome with certainty. Practical consequences:

- **Retries are necessary and dangerous**: retrying a non-idempotent operation (charge a card) can do it twice. Make operations **idempotent** with idempotency keys (Book 06, Chapter 5) and deduplication at the receiver.
- **Timeouts are a trade-off**: too short causes false failure detection and retry storms; too long makes users wait. Base them on measured latency distributions (e.g., p99.9 plus margin), and propagate **deadlines** across calls.
- "Exactly once" delivery over a network is impossible; **exactly-once effect** = at-least-once delivery + idempotent processing (Chapter 6).

## Latency numbers that shape distributed designs

| Operation | Typical time |
|---|---|
| Same-rack round trip | 0.05–0.1 ms |
| Same availability zone | 0.1–0.3 ms |
| Cross-AZ (same region) | 0.5–2 ms |
| Mumbai ↔ Singapore | ~35–60 ms |
| US East ↔ US West | ~60–70 ms |
| US East ↔ Europe (London/Frankfurt) | ~75–90 ms |
| India ↔ US East | ~180–250 ms |
| Speed of light in fibre | ~200 km/ms (~5 µs per km); New York–London (5,570 km) minimum ~56 ms RTT |

A consensus write across three continents needs at least one cross-continent round trip: 100–250 ms. Physics, not engineering, sets this floor. Geo-distributed designs therefore keep most writes local (Chapter 7).

## Time: why clocks cannot order events

Each machine has a quartz clock that **drifts** (typically 10–100 parts per million: up to ~8.6 seconds per day at 100 ppm without correction). **NTP** synchronizes clocks over the network, typically to within a few milliseconds over the internet and well under a millisecond within good data-center networks; **PTP** (IEEE 1588) with hardware timestamping reaches microseconds. Cloud providers offer precise time services (Amazon Time Sync with microsecond-level accuracy on supported instances, Google's internal leap-smeared NTP).

Problems with wall-clock time:

| Problem | Effect |
|---|---|
| Clock skew between nodes | Timestamps from different machines are not comparable to better than the skew |
| Clock jumps (NTP step corrections, VM migration, manual changes) | Time goes **backwards**; durations computed from wall time become negative |
| Leap seconds | Some systems crashed or spun at 100% CPU on the 2012 leap second (Linux kernel bug affecting Java, MySQL, Reddit, Mozilla); providers now "smear" leap seconds over hours; leap seconds are to be abolished by 2035 |
| Pauses | A process can pause (GC, VM suspend, `SIGSTOP`) between reading the clock and using the value |

Rules:

- Use the **monotonic clock** for measuring durations and timeouts (`clock_gettime(CLOCK_MONOTONIC)`, `System.nanoTime()`, `time.monotonic()`, `performance.now()`); it never goes backwards. Use wall-clock time only for displaying and recording when something happened.
- Do not use wall-clock timestamps from different nodes to order events or resolve conflicts unless the skew bound is known and acceptable. **Last-write-wins** with skewed clocks silently drops writes: a node whose clock is 500 ms fast "wins" over a later write from an accurate node.

## Logical clocks

**Lamport clocks** order events consistently with causality without physical time:

```text
each node keeps a counter C
local event or send:     C = C + 1; attach C to the message
receive message with t:  C = max(C, t) + 1
```

If event a happened before b (causally), then C(a) < C(b). The converse does not hold: C(a) < C(b) does not prove a caused b. Ties are broken by node ID to obtain a total order consistent with causality — enough for, e.g., a consistent ordering of operations in replicated state.

**Vector clocks** track one counter per node, so they can determine whether two events are causally ordered or **concurrent**:

```text
A: [A:1, B:0]  write x=1
B: [A:0, B:1]  write x=2            neither vector ≤ the other → concurrent → conflict to resolve
C reads both, merges: [A:1, B:1], resolves (e.g., keeps both as siblings, or applies an app-specific merge)
```

Used by Amazon's original Dynamo, Riak (dotted version vectors), and in CRDT implementations (Chapter 7). Their size grows with the number of writers.

**Hybrid logical clocks (HLC)** combine physical time with a logical counter: timestamps stay close to wall-clock time (useful for humans and for time-based queries) while preserving causality even with skew. Used by CockroachDB, YugabyteDB and MongoDB's cluster time.

**TrueTime** (Google Spanner) exposes time as an interval `[earliest, latest]` with a guaranteed bound on uncertainty (typically a few milliseconds, using GPS and atomic clocks in every data center). Spanner assigns a commit timestamp and then **waits out the uncertainty** before making the commit visible, so timestamps order transactions consistently with real time globally (**external consistency**). AWS's Aurora DSQL and others use precise clock services for similar purposes.

## Process pauses and leases

A node holding a lease ("I am the leader until 10:00:10") can be paused right after checking the lease and resume after it expired, then act as if it were still leader:

```java
while (true) {
    if (lease.isValid()) {            // checks at 10:00:09.9
        // ← 15-second GC pause here
        process(request);             // runs at 10:00:24.9 — another node is now leader
    }
}
```

Martin Kleppmann's analysis of Redis-based distributed locks (Redlock) used exactly this scenario. The fix is not better timing but **fencing tokens**: every lease grant comes with a monotonically increasing number, and the storage system rejects writes carrying an older token than one it has already seen (Chapter 3).

## System models and impossibility results

| Result | Statement | Practical meaning |
|---|---|---|
| **FLP** (Fischer, Lynch, Paterson, 1985) | In a fully asynchronous system, no deterministic consensus protocol can guarantee termination if even one process may crash | Real protocols (Raft, Paxos) are always safe but rely on timeouts (partial synchrony) to make progress |
| **CAP** (Brewer; Gilbert and Lynch) | During a network partition, a system cannot be both linearizable and available to all requests | Choose per operation what happens during partitions (Chapter 2) |
| Two generals | No agreement with certainty over lossy channels | Idempotency, retries, reconciliation |

Practical systems assume **partial synchrony**: the network and processes usually behave within bounds, occasionally do not; protocols stay correct always and make progress when the system behaves.

## What comes next

Because machines fail, data is copied to several of them. Chapter 2 covers replication architectures and the consistency models that state what a read may return when copies differ.

!!! summary "Chapter summary"
    - Partial failure defines distributed systems: a silent node may be slow, dead or partitioned away; gray failures are common and hard.
    - The eight fallacies, real partitions and the two generals problem mean retries, idempotency and explicit timeout/deadline design are mandatory.
    - Latency is bounded by physics: cross-continent round trips cost 70–250 ms.
    - Wall clocks drift, jump and leap; use monotonic clocks for durations; do not order cross-node events by wall time; last-write-wins with skew loses data.
    - Lamport clocks give causally consistent order, vector clocks detect concurrency, HLCs combine both with physical time, TrueTime bounds uncertainty.
    - Pauses invalidate leases; fencing tokens make leases safe. FLP and CAP define what is possible; real systems assume partial synchrony.

!!! exercise "Exercises"
    1. Write a client that calls a test server which randomly delays, drops requests or drops responses; implement idempotency keys so retried "charges" never apply twice.
    2. Measure clock offset between two cloud VMs with `chronyc tracking` and `chronyc sources -v`; record offset and jitter over an hour.
    3. Implement Lamport clocks for three simulated nodes exchanging messages, and show an example where Lamport order differs from wall-clock order with skewed clocks.
    4. Implement vector clocks for a replicated key-value store simulation and detect concurrent writes.
    5. Simulate a lease holder pausing for 15 seconds and show a corrupted write; then add fencing tokens to the storage layer and show it rejected.

!!! quiz "Quiz"
    1. A request to a remote service times out. List the three possible states of the remote operation and what that means for retries.
    2. Why can you not use wall-clock timestamps from different servers to order events reliably?
    3. What do Lamport clocks guarantee, and what do they not tell you?
    4. Why do cloud providers' clock services (such as AWS Time Sync or Google TrueTime) report an uncertainty interval?
    5. What is a gray failure, and why is it harder to handle than a crash?
