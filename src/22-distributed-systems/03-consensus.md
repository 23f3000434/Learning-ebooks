# Consensus: Raft, Paxos, Leader Election, Leases and Fencing

## Where we are

Chapter 2 showed that strong consistency needs nodes to agree. This chapter covers consensus: replicated state machines, Raft in depth (leader election, log replication, safety), Paxos, using coordination services such as etcd and ZooKeeper correctly, leases and fencing tokens, failover timing and what consensus costs. Kubernetes (Book 32) stores all its state in etcd, which uses Raft.

Ideas this chapter uses:

- **Majority (quorum)**: more than half the nodes; any two majorities overlap (Chapter 2).
- **Replicated log**: an ordered list of commands applied by every replica in the same order (Book 21, Chapter 4 used a log for one machine).
- **Split brain**: two nodes both acting as leader (Book 21, Chapter 6).

## The problem

Kubernetes must store which pods run where so that every controller agrees. A database cluster must agree on which node is primary so there are never two. A job scheduler must run each cron job once, not zero times or three times. All of these reduce to **consensus**: getting several nodes to agree on a value (or a sequence of values) despite crashes and message loss. Implementing consensus yourself is almost always a mistake; using it correctly through etcd, ZooKeeper, Consul or a database is essential.

## First principle: a value is decided once a majority of nodes has durably accepted it; any two majorities overlap, so no two different values can both be decided

With **2f + 1** nodes, consensus tolerates **f** crashed nodes: 3 nodes tolerate 1 failure, 5 tolerate 2, 7 tolerate 3. Even numbers add cost without tolerance (4 nodes tolerate only 1, like 3). Clusters are 3 or 5 nodes almost always; more nodes make each write slower (more acknowledgements, more network).

Consensus guarantees:

- **Safety** (always): all nodes that decide, decide the same value, and the value was proposed by someone.
- **Liveness** (when the system is reasonably synchronous and a majority is up): a decision is eventually reached. FLP (Chapter 1) says liveness cannot be guaranteed in a fully asynchronous system; timeouts provide it in practice.

## Replicated state machines

Consensus is used to agree on a **log** of commands. Every node applies the same commands in the same order to a deterministic state machine, so all nodes reach the same state:

```text
client ─► leader: "SET /services/orders → 10.0.3.17"
leader appends to its log, replicates to followers, waits for a majority, then commits
every node applies committed entries in order → identical key-value state
```

This is how etcd (Kubernetes), Consul, ZooKeeper, CockroachDB ranges, TiKV regions, Kafka's KRaft metadata quorum, and MongoDB replica sets (a Raft-derived protocol) work.

## Raft in depth

Raft (Diego Ongaro and John Ousterhout, 2014) was designed to be understandable. Each node is a **follower**, **candidate** or **leader**. Time is divided into numbered **terms**; each term has at most one leader.

### Leader election

1. Followers expect periodic **heartbeats** (empty AppendEntries) from the leader.
2. If a follower hears nothing for its **election timeout** (randomized, e.g., 150–300 ms in the paper; etcd defaults to a 100 ms heartbeat and 1,000 ms election timeout), it becomes a candidate: increments the term, votes for itself, sends **RequestVote** to all.
3. A node grants its vote (once per term) if the candidate's log is **at least as up to date** as its own (compare last entry's term, then index).
4. A candidate with votes from a majority becomes leader and starts sending heartbeats.
5. If two candidates split the vote, both time out and retry; randomized timeouts make repeated splits unlikely.

The "up-to-date log" rule guarantees the new leader has every committed entry.

### Log replication

```text
index:    1    2    3    4    5
leader:  [1:x][1:y][2:z][3:w][3:v]        (term:command)
f1:      [1:x][1:y][2:z][3:w]             missing 5
f2:      [1:x][1:y][2:z][3:w][3:v]
```

1. The leader appends the client's command to its log and sends **AppendEntries(prevIndex, prevTerm, entries, leaderCommit)**.
2. A follower accepts only if its log contains an entry at prevIndex with prevTerm (the **log matching** property); otherwise it rejects, and the leader backs up and retries with earlier entries, overwriting the follower's conflicting uncommitted suffix.
3. An entry is **committed** once stored on a majority (and it is from the leader's current term). The leader applies it and answers the client; followers learn the commit index in later messages.

### Safety details that matter in practice

- Entries must be **persisted (fsync)** before a node acknowledges them; otherwise a crash-restart can "forget" a vote or an entry and break safety. etcd's performance is therefore bounded by disk fsync latency: put etcd on fast SSDs (etcd recommends p99 WAL fsync under 10 ms) and watch `etcd_disk_wal_fsync_duration_seconds`.
- A leader must not commit entries from previous terms by counting replicas alone (the Raft paper's Figure 8 scenario); it commits them indirectly by committing an entry from its own term (often a no-op at the start of the term).
- **Linearizable reads** cannot simply read the leader's state: a deposed leader (partitioned away, not yet aware) might serve stale data. Options: append the read to the log (slow), **ReadIndex** (leader confirms it is still leader with a heartbeat round to a majority, then serves the read once applied up to that index), or **leader leases** (assume leadership for a period shorter than the election timeout — relies on bounded clock drift).
- **Pre-vote** and **check-quorum** extensions prevent a partitioned node from disrupting the cluster with ever-increasing terms when it rejoins.

### Membership changes and snapshots

Adding or removing nodes safely needs care (joint consensus or one-at-a-time changes) — use the tool's procedure (`etcdctl member add` then start the member; learners join as non-voting first). Logs grow forever, so nodes take **snapshots** of the state machine and truncate the log; slow or new followers receive snapshots (InstallSnapshot). etcd's database also needs periodic **compaction** of old revisions and **defragmentation**, and has a default storage quota of 2 GB (`--quota-backend-bytes`, recommended maximum 8 GB); exceeding it puts the cluster into alarm, read-only mode — a known Kubernetes outage cause when too many objects or events accumulate.

## Paxos

Leslie Lamport's **Paxos** (1989, published 1998) is the original practical consensus protocol. Single-decree Paxos has two phases:

1. **Prepare**: a proposer picks a unique proposal number n and asks acceptors to promise to ignore proposals numbered below n; acceptors reply with the highest-numbered proposal they have already accepted, if any.
2. **Accept**: if a majority promised, the proposer sends accept(n, v), where v is the value of the highest-numbered accepted proposal reported (or its own value if none). Acceptors accept unless they promised a higher number. A value accepted by a majority is chosen.

**Multi-Paxos** elects a stable leader to skip phase 1 for successive log entries — in practice similar to Raft. Variants: Fast Paxos, EPaxos (leaderless, commutative commands), Flexible Paxos (quorums for the two phases need only intersect each other, not be majorities). Google's Chubby and Spanner, Amazon's internal systems (DynamoDB replication, Physalia), and Azure Storage use Paxos variants. **ZAB** (ZooKeeper Atomic Broadcast) is a related protocol with primary-order guarantees.

**Byzantine fault tolerant** protocols (PBFT, Tendermint, HotStuff — used in some blockchains) tolerate malicious nodes with 3f + 1 replicas and more message rounds.

!!! challenge "Checkpoint: watch an election"
    Run a 3-node etcd cluster with Docker, write keys, then stop the leader and watch `etcdctl endpoint status` show a new leader; then stop a second node and try to write. You are ready to continue if the cluster elected a new leader within seconds with one node down, refused writes with two down, and you can explain both behaviours with majorities.

## Using coordination services correctly

Applications rarely run consensus directly. They use a coordination service or a database:

| Need | Tool support |
|---|---|
| Leader election | etcd `concurrency.Election`, ZooKeeper ephemeral sequential znodes (Curator `LeaderLatch`), Kubernetes **Lease** objects (`client-go` leaderelection, used by controllers), Consul sessions |
| Distributed locks | etcd/ZooKeeper locks, PostgreSQL advisory locks, DynamoDB conditional writes |
| Configuration and service discovery | etcd/Consul key-value with watches |
| Membership | Ephemeral keys tied to sessions/leases |

### Leases

A **lease** is a lock with a time limit, renewed by keepalives. If the holder crashes, the lease expires and another node can acquire it — unlike a plain lock, which would be held forever.

```go
// etcd: lease-based leader election (Go client)
cli, _ := clientv3.New(clientv3.Config{Endpoints: []string{"etcd-0:2379", "etcd-1:2379", "etcd-2:2379"}})
session, _ := concurrency.NewSession(cli, concurrency.WithTTL(10))   // 10-second lease, auto-renewed
election := concurrency.NewElection(session, "/scheduler/leader")
if err := election.Campaign(ctx, hostname); err != nil { log.Fatal(err) }   // blocks until leader
// leader work here; when session.Done() is closed, leadership is lost — stop immediately
```

### Fencing tokens

As Chapter 1 showed, a paused lease holder may act after its lease expired. The protection is in the **resource**, not the client:

```text
lock service grants: client A token 33 … A pauses … lease expires … client B gets token 34
B writes to storage with token 34 → storage records max token = 34
A wakes, writes with token 33 → storage rejects (33 < 34)
```

etcd provides a natural token: the lease's revision number (`election.Rev()`, or the key's `CreateRevision`); ZooKeeper's `zxid` or znode version. The storage must check tokens — e.g., a database row with a `fencing_token` column updated with `WHERE fencing_token <= $token`, or object-storage conditional writes. Without fencing, any lease-based mutual exclusion is a performance optimization, not a correctness guarantee.

Redis-based locks (`SET key value NX PX 30000`) are fine for **efficiency** (avoid duplicate work) but do not provide correctness under pauses and failover (asynchronous replication can lose the lock key); Redlock does not fix the pause problem. Use them only where occasional double execution is harmless, or add fencing/idempotency.

## How long does failover take?

Failover time = detection (timeouts) + election + clients discovering the new leader. With etcd defaults (1 s election timeout), elections take about 1–2 seconds. Database failover managers (Patroni with a 30 s TTL by default) and managed services take tens of seconds to a few minutes, because false failovers (split-brain risk, cache warmup) are expensive. Shorter timeouts mean faster recovery but more false positives during GC pauses or network blips; tune them against measured pause and latency distributions.

## What consensus costs

- Every committed write: one round trip from leader to a majority + an fsync on each — ~1–5 ms within a region, cross-region RTT when replicas span regions.
- Throughput is limited by the leader; systems shard data into many consensus groups (CockroachDB ranges, TiKV regions, Kafka partitions under KRaft for metadata only) to scale.
- Consensus systems are CP: the minority side of a partition cannot make progress.

## What comes next

Consensus coordinates replicas of one system. Business operations often span several independent services and databases. Chapter 4 covers distributed transactions, sagas and durable workflow engines.

!!! summary "Chapter summary"
    - Consensus decides values via overlapping majorities; 2f + 1 nodes tolerate f crashes; use 3 or 5.
    - Replicated state machines apply a consensus-ordered log deterministically; etcd, ZooKeeper, Consul, CockroachDB, TiKV and KRaft all work this way.
    - Raft: randomized election timeouts, terms, up-to-date-log voting, AppendEntries consistency checks, majority commit; persist before acknowledging; ReadIndex or leases for linearizable reads; pre-vote; snapshots; etcd quotas and compaction.
    - Paxos (prepare/accept), Multi-Paxos, ZAB and BFT protocols are the related family.
    - Use coordination services for leader election and locks via leases; protect resources with fencing tokens; Redis locks are for efficiency only.
    - Failover time is detection + election + rediscovery; consensus costs a majority round trip and fsync per write and is unavailable on the minority side.

!!! exercise "Exercises"
    1. Run a 3-node etcd cluster in Docker; kill the leader and measure election time with `etcdctl endpoint status` in a loop.
    2. Partition one etcd node away (`iptables` or Docker network disconnect) and show it can no longer serve linearizable reads or writes, while serializable (`--consistency=s`) reads still return possibly stale data.
    3. Work through the Raft visualization (raft.github.io) scenarios: leader crash, split vote, network partition with a stale leader.
    4. Implement leader election with Kubernetes Lease objects in a small controller and observe failover when the leader pod is deleted.
    5. Add fencing tokens to a job that writes results to PostgreSQL, and demonstrate that a paused former leader's writes are rejected.

!!! quiz "Quiz"
    1. Why do consensus clusters usually have 3 or 5 nodes, not 4 or 6?
    2. In Raft, why can a node with an out-of-date log not become leader?
    3. A process holds a lock from ZooKeeper, pauses for 40 seconds in garbage collection, then writes to storage. What can go wrong, and how do fencing tokens fix it?
    4. Why is a write to a 5-node consensus cluster spread across three regions slow?
    5. Why should you not build your own consensus for application leader election?
