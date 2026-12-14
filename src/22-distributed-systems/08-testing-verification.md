# Testing and Verifying Distributed Systems, and Learning from Outages

## Where we are

Chapters 1–7 covered the designs. This final chapter covers making sure they work: property-based and model-based testing, fault injection and Jepsen, deterministic simulation testing (as used by FoundationDB and TigerBeetle), formal methods such as TLA+, chaos engineering in production, and learning from published outages. It extends the testing strategy of Book 12, Chapter 4 to distributed systems.

Ideas this chapter uses:

- **Property**: a statement that must hold for all inputs, such as "no acknowledged write is lost".
- **Linearizability checker**: a tool that checks whether a history of operations is consistent with some valid order (Chapter 2).
- **Chaos experiment**: deliberately injecting a failure in a controlled way to test resilience (Book 06, Chapter 5).

## The problem

Distributed bugs appear only under specific interleavings of messages, crashes and timeouts — orderings that unit tests never produce and that happen in production once a month at 3 a.m. A database advertised as "strongly consistent" loses acknowledged writes during a partition. A retry policy that looked harmless turns a small outage into a total one. Finding these requires different testing tools: fault injection, randomized and deterministic simulation, history checkers, formal specification, and careful study of real incidents.

## First principle: the bugs live in rare combinations of concurrency and failure, so you must generate those combinations deliberately and check results against a precise specification

## Property-based and model-based testing

Instead of hand-written examples, generate many random operation sequences and check **properties** that must always hold, comparing the system with a simple **model**:

```python
# Hypothesis stateful test: a key-value client vs a dict model
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, rule, invariant

class KVMachine(RuleBasedStateMachine):
    def __init__(self):
        super().__init__()
        self.model = {}
        self.client = make_test_client()          # your system, e.g., against a local 3-node cluster

    @rule(k=st.sampled_from(["a", "b", "c"]), v=st.integers())
    def put(self, k, v):
        self.client.put(k, v); self.model[k] = v

    @rule(k=st.sampled_from(["a", "b", "c"]))
    def delete(self, k):
        self.client.delete(k); self.model.pop(k, None)

    @rule(k=st.sampled_from(["a", "b", "c"]))
    def get(self, k):
        assert self.client.get(k) == self.model.get(k)

TestKV = KVMachine.TestCase
```

When a property fails, the framework **shrinks** the failing sequence to a minimal reproduction. Tools: Hypothesis (Python), QuickCheck (Haskell, Erlang — Quviq's QuickCheck found bugs in Riak, Volvo car software and more), fast-check (JavaScript), proptest (Rust), jqwik (Java).

!!! challenge "Checkpoint: break a cluster deliberately"
    Using the 3-node etcd (or a database replica set) from Chapter 3, run a client that writes increasing values while you partition the leader with `iptables` or `docker network disconnect`, then heal it. You are ready to continue if you can verify that every acknowledged write is present afterwards, and explain which writes failed and why.

## Fault injection and Jepsen

**Jepsen** (Kyle Kingsbury) tests real distributed databases by running concurrent clients against a cluster while injecting faults — network partitions (via iptables), process crashes and pauses (SIGSTOP), clock skew, disk faults — and recording every operation's invocation and completion. Afterwards, **checkers** verify the history against a consistency model: Knossos and Porcupine for linearizability, **Elle** for transactional isolation anomalies (it infers dependency cycles from list-append and register histories).

Jepsen analyses have found safety violations in many systems at the time of testing — lost acknowledged writes, stale reads, isolation anomalies — in products including MongoDB, Elasticsearch, Redis Raft, etcd (early versions), CockroachDB, YugabyteDB, PostgreSQL (a serializability bug in 12.3), MySQL, Kafka and many others. Vendors usually fixed the bugs or corrected documentation. Two lessons: read Jepsen reports for any datastore you adopt, and do not trust consistency claims that have not been tested under faults.

You can test your own services the same way: run them with fault injection and record histories, then check invariants (no lost acknowledged orders, no double charges, balances sum correctly).

## Deterministic simulation testing

The most effective technique for complex distributed systems: run the **entire system in one process** with simulated network, disks and clocks, driven by a seeded random number generator. Every source of nondeterminism (thread scheduling, message delivery order, timeouts, failures) is controlled by the seed, so any failure is **exactly reproducible** by rerunning with the same seed.

- **FoundationDB** built this from day one; its simulator runs thousands of simulated cluster-hours per real hour with injected failures ("buggification" of code paths) and is credited with its exceptional reliability.
- **TigerBeetle** (financial database) runs its VOPR simulator continuously, simulating years of operation with network, storage and crash faults.
- Antithesis (a commercial deterministic hypervisor from FoundationDB's founders) applies this to unmodified software; Rust's `madsim` and `turmoil`, and Polar Signals' approach, bring it to async Rust.

The design requirement: abstract time, randomness, networking and storage behind interfaces so a simulator can replace them.

## Formal methods

For core protocols, testing cannot cover every interleaving; **model checking** can, for bounded models.

**TLA+** (Leslie Lamport) specifies a system as states and transitions; the TLC model checker explores all reachable states (for small numbers of nodes and messages) and reports violations of safety properties with a counterexample trace.

```tla
---- MODULE TransferSketch ----
EXTENDS Integers
VARIABLES alice, bob, inFlight

Init == alice = 100 /\ bob = 0 /\ inFlight = 0

Debit  == alice >= 10 /\ alice' = alice - 10 /\ inFlight' = inFlight + 10 /\ UNCHANGED bob
Credit == inFlight >= 10 /\ bob' = bob + 10 /\ inFlight' = inFlight - 10 /\ UNCHANGED alice

Next == Debit \/ Credit

MoneyConserved == alice + bob + inFlight = 100      \* invariant checked in every reachable state
NoOverdraft    == alice >= 0
====
```

Amazon Web Services reported (Newcombe et al., "How Amazon Web Services Uses Formal Methods", 2015) that TLA+ found serious, subtle bugs in DynamoDB, S3 and EBS designs — some requiring traces of 35 steps — that had passed extensive testing and review. Other uses: Microsoft (Azure Cosmos DB consistency levels), MongoDB (replication protocol), Elastic, and CockroachDB (parallel commits). **P** (Microsoft, used by AWS for S3's strong consistency work), Alloy, Ivy and proof assistants (Coq/Rocq, Isabelle, Lean; Verdi and IronFleet proved Raft and Paxos implementations correct) go further. AWS also uses lightweight formal methods and automated reasoning extensively (IAM policy analysis with Zelkova, S3 with ShardStore's executable specifications).

## Chaos engineering

**Chaos engineering** (Netflix, 2010s) runs controlled experiments in production-like environments to build confidence that the system tolerates failures:

1. Define **steady state** with business metrics (orders per minute, playback starts).
2. Hypothesize it will continue during a fault.
3. Inject the fault: kill instances (Chaos Monkey), add latency, drop a dependency, fail an availability zone, exhaust disk, skew clocks.
4. Compare with a control group; minimize **blast radius** (small percentage of traffic, quick abort).
5. Fix what breaks; automate the experiment as a regression test.

Tools: AWS Fault Injection Service, Azure Chaos Studio, Gremlin, Chaos Mesh and LitmusChaos (Kubernetes), Toxiproxy (network faults between services in tests), and **game days** where teams rehearse incidents together.

## Patterns behind real outages

Studying public postmortems teaches failure patterns that recur across companies:

| Pattern | Example | Lesson |
|---|---|---|
| **Retry storms / metastable failures** | A brief slowdown triggers client retries that keep the system overloaded even after the original cause is gone (described in "Metastable Failures in Distributed Systems", 2021) | Retry budgets, exponential backoff with jitter, load shedding, circuit breakers |
| **Thundering herd after recovery** | Caches empty, all clients reconnect simultaneously | Jittered reconnects, request coalescing, gradual traffic ramp |
| **Configuration change with global blast radius** | Cloudflare 2019 (regex in WAF rules), Facebook 2021 (backbone command, Chapter 2 of Book 19), CrowdStrike 2024 (a content update crashed ~8.5 million Windows hosts) | Staged rollouts for config and content, not just code; validation; fast rollback |
| **Hidden dependencies and cyclic recovery** | Tools needed to fix an outage depend on the failed system (DNS, auth, deploy pipelines) | Break-glass access paths independent of production |
| **Capacity limits reached by a new code path** | AWS us-east-1 Kinesis 2020: adding servers pushed each front-end server past the OS thread limit (one thread per peer) | Know and monitor every limit, including OS ones |
| **Control plane overload** | AWS 2021 internal network congestion from an automated scaling activity | Separate and protect control planes; rate-limit automation |
| **Race conditions in automation** | AWS us-east-1 October 2025: a race in DynamoDB's DNS management automation left the regional endpoint with an empty DNS record, cascading into many services | Automation needs the same safety reviews and invariants as code paths serving traffic |
| **Clock and leap-second issues** | 2012 leap second (Chapter 1) | Monotonic clocks, smearing |
| **Certificate expiry** | Many outages, e.g., Microsoft Teams 2020, Spotify 2020 | Automate renewal, monitor expiry |

Good postmortems are **blameless**, identify contributing factors (not a single "root cause"), and produce tracked action items. Reading them (the "danluu/post-mortems" list, provider status-page reports, Google SRE case studies) is among the cheapest ways to learn distributed systems.

## A practical testing strategy for a team

| Layer | Practice |
|---|---|
| Unit | Business logic with deterministic clocks and IDs injected |
| Property-based | Serializers, state machines, conflict resolution, idempotency handling |
| Integration with faults | Toxiproxy between services and dependencies: latency, resets, timeouts — verify retries, deadlines, idempotency |
| Consistency checks | Record histories in load tests and check invariants (no lost or duplicated effects) |
| Protocol design | TLA+ or P for any custom coordination protocol before implementation |
| Simulation | Deterministic simulation for core infrastructure you build (databases, schedulers) |
| Production | Chaos experiments with small blast radius, game days, failover drills, postmortem culture |

## What comes next

Book 22 is complete: you understand why distributed systems are hard and how they are built, tested and operated. Book 23 goes down to the level of one machine with many threads: concurrency in depth, covering memory models, locks, lock-free structures, async runtimes and concurrency bugs.

!!! summary "Chapter summary"
    - Distributed bugs hide in rare interleavings of concurrency and failure; generate them deliberately and check against precise specifications.
    - Property-based and model-based tests with shrinking find minimal failing sequences.
    - Jepsen-style testing injects partitions, crashes, pauses and clock skew, then checks histories (Knossos, Porcupine, Elle); many datastores have failed such tests.
    - Deterministic simulation (FoundationDB, TigerBeetle, Antithesis) makes every failure reproducible from a seed.
    - TLA+, P and proof tools verify protocols; AWS found deep bugs this way.
    - Chaos engineering tests resilience with controlled experiments; outages recur in patterns: retry storms, herds, global config pushes, hidden dependencies, limits, control-plane overload, automation races, clocks and certificates.

!!! summary "Book 22 summary"
    You can now reason about partial failure, timeouts, latency and clocks (Lamport, vector, hybrid, TrueTime); compare replication architectures and consistency models from linearizability to eventual consistency with CAP and PACELC; explain Raft and Paxos and use leases with fencing tokens; design cross-service workflows with outboxes, idempotent consumers, sagas and durable execution; partition and rebalance data and detect failures with heartbeats, phi accrual and SWIM; use Kafka with correct durability, ordering and delivery semantics and build stream processing with event time and watermarks; apply CRDTs and choose geo-distribution patterns; and test systems with property-based tests, Jepsen, deterministic simulation, TLA+ and chaos engineering. Next: **Book 23 — Concurrency and Parallel Programming**.

!!! exercise "Exercises"
    1. Write a Hypothesis (or fast-check) stateful test for an LRU cache with TTLs against a simple model.
    2. Put Toxiproxy between a service and its database; inject 2-second latency and connection resets; verify timeouts, retries and idempotency behave as designed.
    3. Write the TLA+ transfer specification above, run TLC, then introduce a bug (credit without checking inFlight) and read the counterexample trace.
    4. Run a Jepsen test from the Jepsen repository against etcd or a database in Docker, and read the resulting report.
    5. Read three public postmortems from different companies and map each to the patterns table; list the action items you would adopt in your own systems.

!!! quiz "Quiz"
    1. Why do ordinary integration tests rarely find distributed-systems bugs?
    2. What makes deterministic simulation testing so effective?
    3. What does a TLA+ model check, and what does it not?
    4. Name three properties a Jepsen-style test of a key-value store should check.
    5. What is the most common root cause in published large-scale outages, and what practice addresses it?
