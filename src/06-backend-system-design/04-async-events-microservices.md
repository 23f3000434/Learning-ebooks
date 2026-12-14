# Asynchronous Systems, Event Streaming and Microservices

## Where we are

Chapter 3 scaled data. This chapter scales work and teams: moving slow work into queues (Book 05, Chapter 7 introduced background jobs), streaming events between services with Kafka-style logs, publishing events reliably with the outbox pattern, coordinating multi-step processes with sagas, and deciding whether microservices are worth their cost.

Ideas this chapter uses:

- **Message queue vs log**: a queue deletes messages once processed; a log (Kafka) keeps an ordered history that many consumers read at their own pace.
- **At-least-once delivery**: a message may be delivered more than once, so consumers must be idempotent.
- **Compensating action**: an operation that undoes the business effect of an earlier step, such as refunding a payment.

## Part 1: Queues and streams

### The problem

Synchronous chains are fragile and slow: if placing an order synchronously calls inventory, payments, email, analytics, recommendations and loyalty points, then the order is as slow as the sum of all calls and fails if **any** of them fails. Bursts of traffic overwhelm every service at once.

### First principle: decouple in time

With **asynchronous messaging**, a producer publishes a message and moves on; consumers process it when they can. This gives:

- **Decoupling**: producers do not know or wait for consumers.
- **Buffering**: the queue absorbs bursts (load leveling).
- **Resilience**: a slow or failed consumer does not break the producer; work waits and is retried.
- **Fan-out**: many consumers react to one event.

### Message queues vs event streams

| | Message queue (work queue) | Event stream (log) |
|---|---|---|
| Examples | RabbitMQ, AWS SQS, BullMQ, Google Cloud Tasks | **Apache Kafka**, Redpanda, AWS Kinesis, Pulsar, Redis Streams |
| Model | Each message is processed by **one** consumer, then deleted | Append-only log; messages kept for a retention period; **many consumer groups** each read at their own offset |
| Replay | No | Yes — re-read history, rebuild state, add new consumers later |
| Ordering | Best-effort (FIFO queues available) | Ordered **within a partition** |
| Use | Background jobs, tasks | Event-driven architecture, CDC, analytics pipelines, activity feeds |

### Kafka essentials

```text
Topic "orders" (3 partitions)
  P0: [e0][e3][e6] ...        Consumer group "email-service":    consumer A ← P0, P1; consumer B ← P2
  P1: [e1][e4][e7] ...        Consumer group "analytics":        consumer X ← P0, P1, P2
  P2: [e2][e5][e8] ...
```

- Producers write events with a **key**; same key → same partition → ordered (e.g., key = `orderId` keeps all events of one order in order).
- Each consumer group tracks its **offset** per partition. Parallelism is limited by partition count.
- Events retained for days or forever (compacted topics keep the latest value per key).

### Delivery guarantees

| Guarantee | Meaning | Reality |
|---|---|---|
| At most once | May be lost, never duplicated | Acknowledge before processing |
| **At least once** | Never lost, may be duplicated | The practical default |
| Exactly once | Neither lost nor duplicated | Only within specific systems (Kafka transactions); end to end, achieve **effectively once** with idempotent consumers |

**Therefore every consumer must be idempotent**: track processed event IDs (in the same transaction as the side effect), use upserts, or make operations naturally idempotent ("set status to shipped" rather than "increment shipped count").

### Ordering, retries and poison messages

- If processing a message fails, retry with backoff; after N attempts send it to a **dead-letter queue (DLQ)** for inspection, so one bad message ("poison pill") does not block the partition.
- Retrying out of order can break per-key ordering; use per-key retry topics or pause the key.
- **Backpressure**: if consumers fall behind, the lag grows; monitor **consumer lag** and autoscale consumers (up to the partition count).

## Part 2: Reliable event publishing

### The dual-write problem

```typescript
await db.insert(order);           // 1. succeeds
await kafka.publish("order.created", order);   // 2. process crashes here → event never published
```

Or the publish succeeds and the DB transaction rolls back → consumers act on an order that does not exist.

### The transactional outbox

```text
BEGIN
  INSERT INTO orders ...
  INSERT INTO outbox (id, aggregate_id, type, payload, created_at) VALUES (...)
COMMIT                                   ← both or neither

Relay process: reads unpublished outbox rows (or tails the DB log via CDC/Debezium)
               → publishes to Kafka → marks published
```

The event is published **at least once**, after the transaction commits. Consumers deduplicate by event ID. The **inbox** pattern on the consumer side stores processed IDs to ensure idempotency.

### Change Data Capture (CDC)

Tools like **Debezium** read the database's write-ahead log and turn every committed change into an event stream — useful for outboxes, cache invalidation, search indexing and feeding analytics, without changing application code.

!!! challenge "Checkpoint: design an order saga"
    Write the steps of an order saga across inventory, payment and shipping services, including what each service does on success and the compensating action when a later step fails. You are ready to continue if every failure point leaves the system consistent (no charged customer without a reserved item, no reserved item without a valid order).

## Part 3: Sagas — multi-step business processes

An order needs: reserve inventory → charge payment → create shipment. Each step is in a different service with its own database. If payment fails, inventory must be released.

### Choreography (events)

```text
Order svc ──OrderCreated──► Inventory svc ──InventoryReserved──► Payment svc ──PaymentCaptured──► Shipping svc
                                    ▲                                 │
                                    └────────PaymentFailed────────────┘  (Inventory releases reservation)
```

Each service reacts to events. Simple for short flows; hard to see and debug the overall process as it grows.

### Orchestration (a coordinator)

An **orchestrator** (a workflow) tells each service what to do and handles compensation:

```text
OrderSaga:
  1. reserveInventory(order)       — on failure: mark order failed
  2. chargePayment(order)          — on failure: releaseInventory(order); mark failed
  3. createShipment(order)         — on failure: refundPayment(order); releaseInventory(order)
  4. markOrderConfirmed(order)
```

Durable workflow engines (**Temporal**, AWS Step Functions, Inngest, Restate) persist each step so the process survives crashes and can wait days (e.g., "cancel if not paid within 30 minutes"). Orchestration is easier to understand, monitor and change for complex flows.

Saga design rules: every step idempotent; every step that can be undone has a compensating action; some steps cannot be undone (an email was sent) — order steps so irreversible actions come last; expose intermediate states (`pending_payment`) to users honestly.

## Part 4: Monolith vs microservices

### Monolith

One deployable application (possibly well-modularized) with one database.

- ✅ Simple to develop, test, deploy, debug; transactions are easy; low latency between modules; low operational cost.
- ❌ At large team sizes: deploy coordination, long builds, one bug can take down everything, scaling is all-or-nothing, one tech stack.

### Microservices

Many small services, each owning a business capability **and its own data**, deployed independently, communicating over the network.

- ✅ Team autonomy, independent deploys and scaling, fault isolation, technology choice per service.
- ❌ Distributed systems problems everywhere: network failures, latency, eventual consistency, distributed transactions (sagas), debugging across services (tracing), versioning contracts, much more infrastructure (service discovery, observability, CI/CD per service).

!!! tip "Monolith first, modular always"
    Start with a **modular monolith**: clear internal module boundaries, each module owning its tables, communicating through defined interfaces (or in-process events). Extract a service only when there is a concrete reason: a team needs independent deploys, a component needs very different scaling or technology, or fault isolation is critical. Many very large companies still run large, well-structured monoliths successfully.

### Designing service boundaries

Use **Domain-Driven Design (DDD)** ideas: identify **bounded contexts** (Catalog, Ordering, Payments, Shipping, Identity), each with its own model and language. A service per bounded context, not per database table. Good boundaries have **high cohesion inside, loose coupling outside** — if two services must always change together or call each other constantly, they are one service.

### Communication between services

| Style | Use when | Tech |
|---|---|---|
| Synchronous request/response | The caller needs the answer now (query) | REST, gRPC |
| Asynchronous events | Others need to react; the caller does not need to wait | Kafka, SNS/SQS, Pub/Sub |
| Asynchronous commands | Request work to be done later | Queues |

Rules: avoid long synchronous chains (latency and failure multiply); prefer events for cross-domain side effects; each service owns its data — **no shared database** between services (it couples them invisibly); keep local copies of needed data from other services' events (e.g., Ordering stores product name and price snapshots).

### Service infrastructure

- **Service discovery**: how services find each other (Kubernetes DNS, Consul).
- **Service mesh** (Istio, Linkerd): mTLS between services, retries, timeouts, traffic shifting, telemetry — without code changes. Adds operational complexity.
- **Distributed tracing**: OpenTelemetry trace IDs propagated through every call and message.
- **Contract testing** and schema registries (for Kafka events with Avro/Protobuf/JSON Schema) to evolve APIs without breaking consumers.

## What comes next

Asynchronous designs remove some failure coupling, but every system still fails in many ways: slow dependencies, crashed machines, overload and bad deploys. Chapter 5 covers designing for failure: timeouts, retries, circuit breakers, bulkheads, load shedding, redundancy and safe deployments.

!!! summary "Chapter summary"
    - Asynchronous messaging decouples, buffers, and fans out. Queues for work; streams (Kafka) for replayable events.
    - At-least-once delivery is the norm → idempotent consumers; DLQs for poison messages; monitor consumer lag.
    - The transactional outbox (or CDC) publishes events reliably with database changes.
    - Sagas coordinate multi-service processes with compensations; orchestration with durable workflows for complex flows.
    - Start with a modular monolith; extract microservices for concrete reasons along bounded contexts; no shared databases.

!!! exercise "Exercises"
    1. Implement an outbox table and a relay that publishes to Redis Streams or Kafka; kill the relay mid-way and verify no event is lost and duplicates are harmless.
    2. Model a hotel booking saga (reserve room → charge card → send confirmation) with compensations, using choreography and then orchestration. Compare.
    3. Split an e-commerce monolith into bounded contexts on paper. Which data does each own? Which events flow between them?

!!! quiz "Quiz"
    1. A service writes an order to its database and then publishes an `OrderCreated` event. The process crashes between the two. What happens, and how does the outbox pattern fix it?
    2. A Kafka topic has 6 partitions and a consumer group has 10 consumers. How many are active? What determines message ordering?
    3. A consumer processes "add ₹100 to wallet" messages with at-least-once delivery. How do you prevent double credit?
    4. Choreography versus orchestration for sagas: describe each and one downside of each.
    5. A team of 8 engineers proposes splitting their monolith into 15 microservices. List three questions you would ask first.
