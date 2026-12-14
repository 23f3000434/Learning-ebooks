# Distributed Transactions, Sagas and Workflow Engines

## Where we are

Chapter 3 covered agreement within one replicated system. This chapter covers operations across independent participants: two-phase commit and why it blocks, why microservices avoid distributed transactions, the transactional outbox, sagas with compensation, and durable workflow engines such as Temporal. It deepens Book 06, Chapter 4 and Book 05, Chapter 7.

Ideas this chapter uses:

- **Atomic commit**: all participants commit or all abort.
- **Compensation**: an action that semantically undoes an earlier step, such as a refund.
- **Idempotency**: repeating an operation has no extra effect (Book 05, Chapter 3).

## The problem

An order requires reserving stock in the inventory service, charging the card through the payment service, and creating a shipment in the logistics service. Each has its own database. If the charge succeeds and the shipment creation fails, what happens to the money and the stock? Within one database, a transaction handles this. Across services and databases, you need a protocol — and each protocol has a cost in latency, availability or complexity.

## First principle: atomic commitment across independent participants requires them to promise before deciding; if you cannot afford blocking promises, replace atomicity with compensation

## Two-phase commit (2PC)

A **coordinator** runs the protocol with all **participants**:

```text
Phase 1 (prepare / voting):
  coordinator → all: "prepare T"
  each participant: write all changes and a PREPARED record durably, hold locks, reply YES (or NO)
Phase 2 (commit / abort):
  if all YES: coordinator durably logs COMMIT, then → all: "commit T"
  otherwise:  → all: "abort T"
  participants apply the decision and release locks
```

A participant that voted YES has given up the right to abort unilaterally: it must wait for the coordinator's decision, holding its locks. If the coordinator crashes after collecting votes and before sending the decision, prepared participants are **blocked** — they cannot commit (others might have voted no) or abort (the coordinator might have decided commit). They wait until the coordinator recovers. This **blocking** is 2PC's fundamental weakness.

Real implementations:

- **XA transactions** (Java JTA with XA-capable databases and message brokers); PostgreSQL's `PREPARE TRANSACTION` / `COMMIT PREPARED`; MySQL XA.
- **Orphaned prepared transactions** hold locks and prevent VACUUM from cleaning up (Book 21, Chapter 7) — operators must find and resolve them (`pg_prepared_xacts`).
- Latency: at least two round trips plus several fsyncs; throughput limited by lock hold times.

**Three-phase commit** adds a pre-commit phase to avoid blocking under some failures, but it assumes bounded network delays and is not safe under partitions; it is rarely used.

### Making the coordinator fault-tolerant

Modern distributed databases avoid the blocking problem by making the coordinator's state itself replicated by consensus:

- **Spanner**: each participant is a Paxos group; the coordinator is also a Paxos group leader; 2PC runs over replicated groups, so a crashed node is replaced by another replica holding the same log.
- **CockroachDB**: a **transaction record** stored in a Raft-replicated range; any node can find it and resolve the transaction's intents (provisional writes) after a coordinator failure. Parallel commits reduce commit latency to about one consensus round in the common case.
- **Percolator** (Google, used for incremental web indexing on Bigtable; adopted by TiDB/TiKV): snapshot isolation over a key-value store using a timestamp oracle, a primary lock per transaction, and secondary locks pointing to it; the primary lock's commit is the commit point, and readers encountering abandoned locks check the primary to roll forward or back.

The lesson: atomic commit is solved inside distributed databases. Choosing one (Book 21, Chapter 8) is usually better than building cross-database transactions yourself.

## Why microservices avoid distributed transactions

Across services owned by different teams, with different databases, message brokers and third-party APIs (a payment provider will not join your XA transaction), 2PC is impractical: it couples availability (any participant down blocks everyone), holds locks across network calls, and requires all participants to support the protocol. Instead, services use **local transactions plus messages**, accepting **eventual consistency** with explicit handling of failures.

## The transactional outbox

The basic building block: change your database and record an event **in the same local transaction**, then publish the event asynchronously.

```sql
BEGIN;
INSERT INTO orders (id, customer_id, status, total) VALUES ('ord_9001', 42, 'pending', 2499);
INSERT INTO outbox (id, aggregate_id, type, payload)
VALUES (gen_random_uuid(), 'ord_9001', 'OrderCreated', '{"orderId":"ord_9001","total":2499}');
COMMIT;
```

A relay (a polling publisher, or CDC with Debezium reading the WAL — Book 21, Chapter 6) publishes outbox rows to Kafka/RabbitMQ and marks them sent. Because publishing can happen more than once (crash after publishing, before marking), consumers must be **idempotent** — record processed event IDs in their own database in the same transaction as their changes (the **inbox** pattern):

```sql
BEGIN;
INSERT INTO processed_events (event_id) VALUES ($1);         -- unique constraint: duplicate → conflict → skip
UPDATE inventory SET reserved = reserved + $qty WHERE sku = $sku AND available - reserved >= $qty;
COMMIT;
```

This avoids the **dual-write problem** (writing to the database and publishing to a broker as two separate operations, where a crash between them leaves them inconsistent).

!!! challenge "Checkpoint: design a saga"
    Design a saga for "book a trip": reserve flight, reserve hotel, charge card, with compensations for each step. Write what happens when the hotel fails after the flight succeeded, and when a compensation itself fails. You are ready to continue if every step and compensation is idempotent, and failed compensations are retried or escalated, never silently dropped.

## Sagas

A **saga** is a sequence of local transactions, each with a **compensating transaction** that semantically undoes it if a later step fails.

```text
1. Orders:     create order (PENDING)            compensation: mark order CANCELLED
2. Inventory:  reserve items                       compensation: release reservation
3. Payments:   charge card                         compensation: refund
4. Shipping:   create shipment                     (no compensation needed if last; or cancel shipment)
5. Orders:     mark order CONFIRMED

if step 4 fails → run compensations 3, 2, 1 in reverse: refund, release, cancel
```

Key properties:

- Compensation is **semantic**, not a rollback: a refund is a new transaction; the customer may see a charge and a refund. Some actions cannot be compensated (an email was sent; a package left the warehouse) — put them **last** or make them pivot points after which the saga only moves forward (retry until success).
- **No isolation**: other transactions can see intermediate states (an order PENDING, stock reserved). Countermeasures: semantic locks (status fields like PENDING that others respect), commutative updates, re-reading values before acting, and ordering steps so that riskier ones come first.
- Every step and compensation must be **idempotent** and **retryable** — they will be retried after timeouts.

### Choreography vs orchestration

| Style | How | Pros | Cons |
|---|---|---|---|
| **Choreography** | Each service reacts to events from others (`OrderCreated` → inventory reserves → `StockReserved` → payment charges ...) | Loose coupling, no central component | Flow is implicit and spread across services; hard to see, change and debug; cyclic dependencies |
| **Orchestration** | A central orchestrator tells each service what to do and tracks state | Explicit flow, easy to reason about, central timeouts and compensation | Orchestrator is an extra component (must be durable and highly available) |

For flows with more than two or three steps, orchestration is usually easier to operate.

## Durable workflow engines

Implementing orchestration reliably (persisting state after every step, retrying with backoff, timers that survive restarts, handling crashes mid-step) is hard. **Durable execution** engines do it for you:

| Engine | Model |
|---|---|
| **Temporal** (and Cadence, its predecessor at Uber) | Workflows written as ordinary code; the engine records an event history and **replays** it to rebuild state after failures; activities are retried per policy |
| AWS Step Functions | JSON/YAML state machines with retries, waits, parallel branches; integrates with AWS services |
| Azure Durable Functions, Google Workflows | Similar managed offerings |
| Restate, DBOS, Inngest | Lightweight durable execution with database-backed journals |
| Camunda / Zeebe | BPMN-based business process orchestration |

A Temporal workflow for the order saga (TypeScript SDK):

```typescript
import { proxyActivities } from "@temporalio/workflow";
import type * as acts from "./activities";

const { reserveStock, releaseStock, chargeCard, refundCard, createShipment } =
  proxyActivities<typeof acts>({
    startToCloseTimeout: "30 seconds",
    retry: { maximumAttempts: 5, initialInterval: "1s", backoffCoefficient: 2 },
  });

export async function orderSaga(order: { id: string; items: Item[]; amount: number }) {
  const compensations: Array<() => Promise<void>> = [];
  try {
    await reserveStock(order.id, order.items);
    compensations.unshift(() => releaseStock(order.id));

    const chargeId = await chargeCard(order.id, order.amount);   // activity uses order.id as idempotency key
    compensations.unshift(() => refundCard(chargeId));

    await createShipment(order.id);
  } catch (err) {
    for (const compensate of compensations) await compensate();
    throw err;
  }
}
```

The workflow code must be **deterministic** (no direct I/O, random numbers or wall-clock reads; use the SDK's APIs) because it is replayed from history after worker crashes. Activities hold the side effects and must be idempotent.

## Exactly-once, precisely

"Exactly-once" claims always mean: **effects** happen once, achieved by at-least-once delivery plus deduplication or idempotent processing, within a defined boundary.

| Context | Mechanism |
|---|---|
| Kafka producer → broker | Idempotent producer (producer ID + sequence numbers per partition; broker drops duplicates) |
| Kafka read-process-write | Transactions: consumer offsets and output records committed atomically (`isolation.level=read_committed` consumers) — exactly-once **within Kafka** (Chapter 6) |
| Stream processors (Flink) | Distributed snapshots (checkpoints) + transactional or idempotent sinks |
| Service ↔ external API | Idempotency keys honored by the API (Stripe's `Idempotency-Key` header) |
| Service ↔ database | Inbox table / unique constraints on event IDs |

Side effects outside the boundary (emails, third-party calls without idempotency support) can still happen twice; design them to tolerate it or to check state first.

## Reconciliation

Even with careful protocols, distributed state drifts: bugs, manual fixes, partial outages, third-party discrepancies. Production financial and inventory systems run **reconciliation jobs** that compare sources of truth (internal ledger vs payment provider settlement reports, orders vs shipments) and raise or fix discrepancies. Treat reconciliation as a required component, not a sign of failure.

## What comes next

Transactions and sagas coordinate operations. To scale, data itself must be split across many nodes. Chapter 5 covers partitioning, rebalancing, routing and how a cluster knows which nodes are alive.

!!! summary "Chapter summary"
    - 2PC provides atomic commit across participants but blocks when the coordinator fails after prepare; XA and prepared transactions hold locks and need operational care.
    - Distributed databases make 2PC safe by replicating coordinator and participant state with consensus (Spanner, CockroachDB, Percolator/TiDB).
    - Across microservices, use local transactions plus the outbox (with CDC or polling) and idempotent inbox consumers to avoid dual writes.
    - Sagas replace atomicity with compensations; they lack isolation, so use semantic locks, idempotent retryable steps, and put non-compensable steps last.
    - Prefer orchestration for multi-step flows; durable execution engines (Temporal, Step Functions, Restate) handle persistence, retries and timers — workflow code must be deterministic.
    - Exactly-once means exactly-once effects inside a boundary via idempotency and transactions; reconcile sources of truth regularly.

!!! exercise "Exercises"
    1. Use PostgreSQL `PREPARE TRANSACTION` in two databases to implement a manual 2PC; kill the coordinator after prepare and observe the locks held.
    2. Implement the outbox pattern with Debezium publishing to Kafka, and an idempotent consumer with an inbox table; inject duplicate deliveries and verify correctness.
    3. Write the order saga with Temporal (local dev server), inject failures in `createShipment`, and observe compensation and retries in the Temporal UI.
    4. Identify which steps of a hotel booking flow (reserve room, charge deposit, send confirmation email, notify the hotel) are compensable, and order them accordingly.
    5. Write a reconciliation job that compares an internal payments table with a CSV settlement report and reports missing, extra and mismatched amounts.

!!! quiz "Quiz"
    1. Why does two-phase commit block if the coordinator crashes after participants vote yes?
    2. What problem does the transactional outbox solve, and how?
    3. What isolation do sagas lack, and give an anomaly it can cause?
    4. Orchestration versus choreography for sagas: give one advantage of each.
    5. What does a durable workflow engine persist so that a workflow survives crashes?
