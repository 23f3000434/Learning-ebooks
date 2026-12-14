# CRDTs, Local-First Software and Geo-Distributed Architecture

## Where we are

Chapter 6 covered ordered logs. This chapter covers designs that do not need a single order: CRDTs (data types whose replicas converge regardless of update order), sequence CRDTs for collaborative editing, their costs, local-first software that works offline, and geo-distributed architecture across regions. It builds on the real-time collaboration of Book 03, Chapter 8 and the consistency models of Chapter 2.

Ideas this chapter uses:

- **Commutative and idempotent operations**: order and repetition do not change the result.
- **Strong eventual consistency**: replicas that received the same updates are in the same state.
- **Region**: a geographic group of data centres with tens to hundreds of milliseconds between regions (Book 08, Chapter 5).

## The problem

Two people edit the same document, one on a plane without connectivity. A shopping cart is updated in two regions during a network partition. A global application wants users in Sydney and Frankfurt to write with local latency. Without coordination there will be concurrent conflicting updates; the question is how they merge. Conflict-free replicated data types give merges that are guaranteed to converge, and geo-distribution patterns decide when coordination is worth its latency.

## First principle: if every update commutes — or merging states is associative, commutative and idempotent — replicas that have seen the same updates reach the same state regardless of order

## Strong eventual consistency

**CRDTs** (conflict-free replicated data types; Shapiro et al., 2011) guarantee **strong eventual consistency**: any two replicas that have received the same set of updates are in the same state — without consensus, locks or a central server. Replicas accept writes locally (always available) and exchange states or operations later.

Two families:

| Type | What is sent | Requirement |
|---|---|---|
| **State-based (CvRDT)** | Whole state (or deltas); receivers **merge** | Merge must be a join: commutative, associative, idempotent (states form a semilattice); tolerates duplication and reordering |
| **Operation-based (CmRDT)** | Operations | Concurrent operations must commute; delivery must be exactly-once and causal (needs a reliable broadcast layer) |

## Basic CRDTs

**G-Counter** (grow-only counter): one counter per replica; increment your own; merge with element-wise max; value is the sum.

```python
class GCounter:
    def __init__(self, replica_id):
        self.id, self.counts = replica_id, {}
    def increment(self, n=1):
        self.counts[self.id] = self.counts.get(self.id, 0) + n
    def merge(self, other):
        for r, c in other.counts.items():
            self.counts[r] = max(self.counts.get(r, 0), c)
    def value(self):
        return sum(self.counts.values())

a, b = GCounter("A"), GCounter("B")
a.increment(3); b.increment(2); b.increment(1)
a.merge(b); b.merge(a)
assert a.value() == b.value() == 6           # merged in any order, any number of times
```

**PN-Counter**: two G-Counters (increments and decrements); value = P − N. Likes, view counts, inventory adjustments across regions.

**LWW-Register**: keep the value with the highest (timestamp, replica ID). Converges, but loses concurrent writes (Chapter 2) — acceptable for fields like "profile photo URL", not for collaborative text.

**MV-Register** (multi-value): keeps all concurrent values (detected with version vectors), letting the application or user choose — Amazon's shopping cart behaviour.

**Sets**:

| Set | Semantics | Issue |
|---|---|---|
| G-Set | Add only | No removal |
| 2P-Set | Add set + remove set (tombstones) | Removed elements can never be re-added |
| **OR-Set** (observed-remove) | Each add gets a unique tag; remove deletes only tags it has observed | Concurrent add and remove → **add wins**; the common practical choice |

**Maps and JSON**: nested CRDTs per key (Riak's maps; Automerge documents).

!!! challenge "Checkpoint: converge two editors"
    Use Yjs or Automerge to make two document replicas, edit both while "offline" (no sync), including edits at the same position, then sync both ways. You are ready to continue if both replicas end with identical content regardless of sync order, and you can explain how concurrent inserts at the same position are ordered.

## Sequence CRDTs and collaborative editing

Text editing is the hardest case: concurrent inserts at the same position must interleave deterministically, and deletes must not disturb positions others refer to. Sequence CRDTs give each character a unique, ordered identifier instead of an index:

| Algorithm | Approach | Used in |
|---|---|---|
| RGA (replicated growable array) | Each element references its predecessor's ID; concurrent inserts ordered by timestamp/ID | Automerge (variant) |
| **YATA** | Inserts reference left and right neighbours at insertion time | **Yjs** (used by many editors, e.g., via TipTap/ProseMirror, Lexical bindings) |
| Logoot / LSEQ | Dense position identifiers between neighbours | Research, some products |
| Fugue | Minimizes interleaving anomalies | Recent research (2023), adopted in some libraries |

Modern implementations (Yjs, Automerge 2.x, Loro, Diamond Types) are fast: Yjs and Automerge handle documents with hundreds of thousands of operations, compress history, and run in browsers.

**Operational transformation (OT)** is the older alternative used by Google Docs: operations are transformed against concurrent operations by a central server. OT needs a server to order operations; CRDTs work peer-to-peer and offline. Figma uses a server-authoritative approach with CRDT-inspired properties for its object properties.

```javascript
// Yjs: two replicas converge after exchanging updates
import * as Y from "yjs";
const docA = new Y.Doc(), docB = new Y.Doc();
docA.getText("t").insert(0, "Hello world");
Y.applyUpdate(docB, Y.encodeStateAsUpdate(docA));            // sync B from A

docA.getText("t").insert(5, ",");                             // concurrent edits
docB.getText("t").insert(11, "!");
Y.applyUpdate(docB, Y.encodeStateAsUpdate(docA));            // exchange in any order
Y.applyUpdate(docA, Y.encodeStateAsUpdate(docB));
console.log(docA.getText("t").toString(), docB.getText("t").toString());   // "Hello, world!" twice
```

## Costs and limits of CRDTs

- **Metadata growth**: tombstones for deleted elements and per-replica vectors; garbage collection requires knowing all replicas have seen a deletion (a coordination step, done lazily).
- **Invariants that need coordination cannot be CRDTs**: "balance must not go below zero", "username must be unique", "at most 100 seats sold". Concurrent operations that individually respect the invariant can violate it together. These need consensus, escrow (pre-allocating quotas to replicas — each region may sell up to 30 seats without coordinating), or reservation patterns.
- **Semantic conflicts** still exist: two users rename the same file differently; the CRDT converges to one deterministic result, which may not be what users meant. Product design must surface conflicts where they matter.

## Local-first software

**Local-first** applications (term from Ink & Switch, 2019) keep the primary copy of data on the user's device, work offline, sync in the background, and support real-time collaboration — CRDTs make this feasible. Tools: Automerge with automerge-repo, Yjs with y-websocket/Hocuspocus, Replicache/Zero, ElectricSQL and PowerSync (sync PostgreSQL to local SQLite), Liveblocks, and Apple's CloudKit-style sync. The server becomes a relay and backup, not the only source of truth.

## Geo-distributed architectures

Users are global; light is slow (Chapter 1). Patterns for multi-region systems:

| Pattern | Writes | Reads | Consistency | Failover |
|---|---|---|---|---|
| **Single primary region + read replicas elsewhere** | Remote users pay cross-region latency on writes | Local, possibly stale | Strong on primary | Promote another region (RPO = replication lag) |
| **Home region per user/tenant** (geo-partitioning) | Local for users in their home region | Local | Strong per partition | Per-partition failover |
| **Multi-region consensus** (Spanner, CockroachDB, Aurora DSQL) | Consensus round trip across regions (tens to 100+ ms), or local with regional tables | Local with follower/stale reads, or leader reads | Strong (strict serializable) | Automatic, RPO 0 |
| **Active-active with conflict resolution** (DynamoDB global tables, Cassandra multi-DC, CRDTs) | Local | Local | Eventual (LWW in DynamoDB global tables by default; DynamoDB also offers a multi-region strong consistency mode) | Automatic; conflicts resolved by rules |
| **Active-passive (DR)** | Primary region only | Primary | Strong | Manual or automated switch to standby region |

CockroachDB-style **locality controls** make the trade-off explicit per table: `REGIONAL BY ROW` tables keep each row's leaseholder in its home region (local reads and writes for its users); `GLOBAL` tables serve fast reads everywhere at the cost of slower writes; survival goals choose between surviving zone failures (lower latency) and region failures (writes need cross-region consensus).

### Practical rules for multi-region design

1. Start with **why**: latency for global users, regulatory data residency (GDPR, India's DPDP Act, data localisation rules for payment data), or disaster recovery — each implies a different design.
2. Classify data: user-owned data can be geo-partitioned; global reference data (product catalog) can be replicated read-mostly; globally unique constraints (usernames, payments idempotency) need a single authority or consensus.
3. Make cross-region calls **asynchronous** wherever possible; budget explicitly for synchronous ones.
4. Design for **regional failover**: stateless services in every region, data replicated, DNS/anycast routing that shifts traffic (Book 19), and regular failover drills — Netflix's region evacuation exercises are the well-known example.
5. Watch costs: cross-region data transfer is billed per GB, and multi-region databases multiply storage and compute.

## What comes next

Distributed systems fail in rare combinations of timing and faults that normal tests miss. The final chapter covers how to test and verify them: property-based testing, fault injection and Jepsen, deterministic simulation, formal methods and learning from real outages.

!!! summary "Chapter summary"
    - CRDTs give strong eventual consistency without coordination: state-based merges must be commutative, associative and idempotent; operation-based CRDTs need commuting ops and causal delivery.
    - Counters (G/PN), registers (LWW, MV), sets (OR-Set, add-wins), maps and sequence CRDTs (RGA, YATA/Yjs, Fugue) cover most collaborative data; OT is the server-ordered alternative.
    - CRDTs cost metadata and cannot enforce invariants like non-negative balances or uniqueness — those need consensus or escrow.
    - Local-first apps keep primary data on devices and sync with CRDT-based tools.
    - Multi-region patterns: primary + replicas, home-region partitioning, multi-region consensus, active-active with conflict resolution, and active-passive DR; choose per data class with latency, residency and failover in mind.

!!! exercise "Exercises"
    1. Implement an OR-Set with unique tags, and show that concurrent add and remove of the same element results in the element being present after merge.
    2. Build a minimal collaborative text editor with Yjs and y-websocket; edit offline in one browser tab and online in another, then reconnect.
    3. Show with a simulation that a PN-Counter cannot enforce "stock ≥ 0" across two replicas, then implement escrow (split stock into per-replica quotas).
    4. Design the data placement for a global ride-hailing app (riders, drivers, trips, payments, pricing) across three regions, stating consistency per data class.
    5. Measure write latency for a 3-region CockroachDB (or simulated with `tc netem` delays) for `REGIONAL BY ROW` vs `GLOBAL` tables.

!!! quiz "Quiz"
    1. How does a G-Counter (grow-only counter) CRDT work, and why can it not simply store one integer?
    2. Why can a CRDT not enforce the invariant "account balance never below zero"?
    3. What metadata costs do sequence CRDTs carry, and how do libraries reduce them?
    4. A global app has users in Mumbai, Frankfurt and Virginia. Compare a single-region primary with multi-region active-active writes.
    5. What does local-first software give users, and what does it make harder?
