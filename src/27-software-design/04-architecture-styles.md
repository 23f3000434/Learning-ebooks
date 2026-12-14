# Architecture Styles: Layers, Hexagons, Modular Monoliths, Microservices and Events

## The problem

Architecture decisions are the ones that are expensive to change: how code is divided into modules and services, how they communicate, and where data lives. Teams copy the architecture of companies 100 times their size and end up with 40 microservices for 6 engineers. Other teams grow a monolith until 200 engineers queue behind one deployment pipeline. Choosing well requires knowing what each style optimizes for and what it costs.

## First principle: architecture is the set of structural decisions that are costly to reverse, chosen to meet the system's most important quality attributes — and every style trades some qualities for others

## Quality attributes drive architecture

Functional requirements say what the system does. **Quality attributes** decide how it must be structured:

| Attribute | Example requirement |
|---|---|
| Performance | p99 checkout latency < 300 ms at 2,000 req/s |
| Scalability | 10× traffic during sales events |
| Availability | 99.95% monthly; survive the loss of an availability zone |
| Modifiability | A pricing rule change ships in one day by one team |
| Deployability | Each team deploys independently, multiple times a day |
| Security and compliance | Card data isolated (PCI DSS scope); data residency in India |
| Observability | Any request traceable end to end |
| Cost | Infrastructure < 8% of revenue |

Make these concrete and measurable early: an architecture can only be evaluated against them. Techniques like ATAM (Architecture Tradeoff Analysis Method) formalize this; in practice, a page listing the top five attributes with scenarios is enough.

## Layered architecture

```text
presentation (controllers, views)
      ↓
application (use cases, transactions)
      ↓
domain (entities, rules)
      ↓
infrastructure (database, external APIs)
```

Each layer depends only on the one below. It is simple and familiar, the default in many frameworks. Problems:

- Business logic tends to leak into controllers or SQL.
- The domain depends on infrastructure, so its tests need a database.
- **Horizontal slicing**: one feature touches every layer, and code for unrelated features sits side by side in each layer (`controllers/`, `services/`, `repositories/`).

## Hexagonal architecture (ports and adapters), clean and onion architecture

Alistair Cockburn's **hexagonal architecture** puts the domain and application logic at the centre. The core defines **ports**, which are interfaces for what it needs (`OrderRepository`, `PaymentGateway`, `Clock`) and what it offers (use cases). **Adapters** implement the ports for specific technologies. **Clean architecture** (Robert Martin) and **onion architecture** are variants of the same rule: **dependencies point inward, toward policy**.

```text
            HTTP controller   CLI   Kafka consumer          ← driving (primary) adapters
                     \         |        /
                   [ use cases / application services ]
                   [        domain model               ]
                     /         |        \
         Postgres repo   Stripe gateway   SES email sender   ← driven (secondary) adapters
```

A project layout organized by feature, with ports and adapters inside it:

```text
src/
  ordering/
    domain/           order.ts, money.ts, events.ts             (no imports from infrastructure)
    application/      place-order.ts, pay-order.ts, ports.ts    (interfaces: OrderRepository, PaymentGateway)
    adapters/
      http/           order-routes.ts
      persistence/    pg-order-repository.ts
      payments/       stripe-gateway.ts
  shipping/
    ...
  main.ts             composition root: wires adapters into use cases
```

Benefits:

- The core is tested with in-memory fakes in milliseconds.
- Infrastructure can be replaced (Postgres → DynamoDB, Stripe → Razorpay) by writing a new adapter.
- The same use case can be driven by HTTP, a queue or a CLI.

Costs: more interfaces and mapping code. That is not worth it for simple CRUD.

**Enforce dependency rules** with tools rather than goodwill:

- ArchUnit (Java): "classes in `..domain..` must not depend on `..adapters..`";
- dependency-cruiser or ESLint `import/no-restricted-paths` (TypeScript);
- import-linter (Python);
- Go's `internal/` packages.

```java
@ArchTest
static final ArchRule domainIsIndependent = noClasses()
        .that().resideInAPackage("..domain..")
        .should().dependOnClassesThat().resideInAnyPackage("..adapters..", "org.springframework..", "jakarta.persistence..");
```

## Modular monolith

A **modular monolith** is one deployable application divided into modules with strong boundaries. The modules usually follow bounded contexts (Chapter 3). Each module:

- exposes a small public API (an interface or a facade) and hides everything else;
- owns its data, as separate schemas or tables accessed only through that module;
- communicates with other modules through API calls or in-process events.

```text
monolith/
  modules/
    catalog/    api/ (public)   internal/ (private)   db schema: catalog
    ordering/   api/            internal/              db schema: ordering
    payments/   api/            internal/              db schema: payments
  platform/     auth, logging, config
```

It gives most of the modularity benefits of microservices without distributed-systems costs:

- in-process calls with no network failures;
- ACID transactions where needed;
- one deployment and one place to debug and refactor.

Shopify (a very large Rails modular monolith, using its Packwerk tool to enforce boundaries), Basecamp and many fast-growing companies run this way. Spring Modulith supports the approach in Java.

If a module later needs independent scaling or deployment, extracting it into a service is straightforward because its boundaries and data ownership already exist. Extracting a service from an unstructured "big ball of mud" is extremely hard.

## Microservices

**Microservices** are independently deployable services, each owning its data and organized around business capabilities, communicating over the network.

| Benefit | Cost |
|---|---|
| Independent deployment and release cadence per team | Network failures, latency, partial failures everywhere (Book 22) |
| Independent scaling of hot components | Distributed transactions → sagas, outbox, eventual consistency |
| Technology choice per service | Operational overhead: CI/CD, monitoring, on-call, security per service |
| Fault isolation (if designed well) | Debugging across services requires distributed tracing |
| Team autonomy at scale (dozens of teams) | Data spread across services: joins become API calls or replicated read models |
| | Contract management and versioning between services |

When microservices make sense:

- Many teams (roughly 5–10 or more) are blocked by a shared deployment.
- Parts of the system have very different scaling, availability or security needs. A PCI-scoped payment service is a common first extraction.
- The organization can afford the platform: CI/CD, observability, service mesh or gateways, and on-call per service.

### The distributed monolith

The worst outcome is services that are:

- deployed separately but must be **released together**;
- linked by **chains of synchronous calls** (A → B → C → D for every request, so availability multiplies: 0.999⁴ ≈ 0.996);
- reading from a **shared database**;
- sharing libraries that encode domain logic.

You pay all the costs of distribution and get none of the benefits. Symptoms: "we need to coordinate deploys of 5 services for this feature"; a single slow service degrades everything.

Prevention:

- Draw boundaries along bounded contexts.
- Make each service own its data, with no shared tables.
- Prefer asynchronous events for propagating changes.
- Keep synchronous call chains shallow, with timeouts and fallbacks.
- Version APIs and keep them backward compatible (Chapter 5).

### Migrating from a monolith: the strangler fig

Do not rewrite. Incrementally route functionality to new components:

1. Put a routing layer (API gateway, reverse proxy, or a facade inside the monolith) in front of the monolith.
2. Pick a well-bounded capability (notifications, search, payments) and build it as a new module or service.
3. Route traffic for that capability to the new implementation, with feature flags and shadow traffic to compare outputs.
4. Migrate its data, using change data capture (Debezium, Book 22, Chapter 6) to keep the two sides in sync during the transition.
5. Remove the old code. Repeat with the next capability.

## Event-driven architecture

Components communicate by producing and consuming events through a broker (Kafka, Pulsar, RabbitMQ, cloud pub/sub).

| Style | Event content | Use |
|---|---|---|
| **Event notification** | "OrderPaid {orderId}" — consumers call back for details | Loose coupling; extra calls; possible read-after-event races |
| **Event-carried state transfer** | "OrderPaid {orderId, customerId, lines, total, address}" | Consumers build local read models; no callbacks; larger events, schema coupling |
| **Event sourcing** | Events are the source of truth; current state is derived by replaying them | Full audit history, temporal queries, rebuilding projections; complex (versioning events, snapshots, GDPR deletion) |

**CQRS** (Command Query Responsibility Segregation) separates the write model, which enforces invariants and is often aggregates, from read models optimized for queries. Read models are often built from events and denormalized into search indexes or materialized views. It is useful when reads and writes have very different shapes or scales, such as product search versus inventory updates. It adds eventual consistency between the write side and the read side, and the UI must handle it, for example by showing "your order is being processed".

Event-driven pitfalls:

- **Invisible flows.** Nobody can see the end-to-end business process. Document the flows, trace across asynchronous hops with context propagation, and consider orchestration (Temporal, Step Functions) for complex processes instead of long choreographies.
- **Duplicates and ordering.** Consumers must be idempotent, and ordering is only guaranteed per partition key (Book 22, Chapter 6).
- **Schema evolution.** Use a schema registry and compatibility rules (Chapter 5).

## Serverless and other styles

- **Serverless functions** (AWS Lambda, Cloud Run functions, Cloudflare Workers): event-triggered code with no server management and scale-to-zero. They suit spiky or low-volume workloads, glue code and edge logic. Watch for cold starts, execution time limits, per-invocation cost at high volume, and vendor coupling.
- **Space-based and cell-based architectures**: split the whole stack into independent **cells**, each serving a subset of customers, to limit the blast radius of failures and deployments. AWS, Slack and DoorDash use cells.
- **Micro-frontends**: independently deployed frontend slices owned by separate teams (Book 03). They carry the same trade-offs as microservices, applied to the UI.

## Documenting architecture

### C4 model

Simon Brown's **C4 model** describes software at four zoom levels:

1. **Context**: the system, its users and the external systems it talks to.
2. **Containers**: deployable units such as web app, API, database, queue and workers, and how they communicate.
3. **Components**: major modules inside a container.
4. **Code**: classes. This level is rarely drawn by hand.

Diagrams as code (Structurizr DSL, Mermaid, PlantUML) live in the repository and are reviewed like code.

```text
workspace {
  model {
    customer = person "Customer"
    shop = softwareSystem "Shop" {
      web = container "Web App" "Next.js"
      api = container "Orders API" "Java 25, Spring Boot"
      db  = container "Orders DB" "PostgreSQL 17"
      bus = container "Event Bus" "Kafka"
    }
    stripe = softwareSystem "Stripe" "Payments" "External"
    customer -> web "Browses and buys"
    web -> api "JSON/HTTPS"
    api -> db "SQL"
    api -> bus "Publishes OrderPaid"
    api -> stripe "Charges cards"
  }
}
```

### Architecture Decision Records

An **ADR** is a short document, about one page, that captures one significant decision. ADRs are numbered and stored in the repository (`docs/adr/0007-use-modular-monolith.md`).

```markdown
# 7. Use a modular monolith for the order platform

Status: Accepted (2026-02-10)

## Context
6 engineers, one product, expected growth to ~20 engineers in 18 months. Checkout needs ACID
across ordering and payments state. No platform team for service mesh, per-service CI, on-call.

## Decision
One Spring Boot deployable with modules per bounded context (catalog, ordering, payments,
shipping), separate schemas, boundaries enforced by Spring Modulith and ArchUnit tests.
Modules communicate via public APIs and in-process events published through an outbox.

## Consequences
+ Simple operations, in-process transactions, fast refactoring.
- One deployment pipeline; a bad deploy affects everything (mitigated by canaries).
- Revisit when a module needs independent scaling or > 3 teams contend on releases.
```

ADRs prevent re-litigating decisions, onboard new engineers quickly, and record **why**. The why is the information that is lost first.

!!! summary "Chapter summary"
    - Architecture is the costly-to-reverse structure, chosen against measurable quality attributes.
    - Layered architecture is simple but couples domain to infrastructure; hexagonal/clean architecture inverts dependencies toward the core with ports and adapters, organized by feature, enforced by tools.
    - A modular monolith gives strong module boundaries and data ownership with in-process simplicity and is the best default for most teams; extraction later is easy.
    - Microservices buy independent deployment, scaling and team autonomy at the cost of distributed-systems complexity; avoid the distributed monolith; migrate with the strangler fig and CDC.
    - Event-driven styles: notification, state transfer, event sourcing, CQRS; handle duplicates, ordering, schema evolution and invisible flows.
    - Serverless, cells and micro-frontends fit specific needs; document with C4 diagrams as code and ADRs.

!!! exercise "Exercises"
    1. Write the top five quality-attribute scenarios for a system you work on, with measurable targets.
    2. Restructure one feature of a layered application into a hexagonal layout and add an architecture test that enforces the dependency rule.
    3. Design module boundaries for a modular monolith of an online-learning platform, including data ownership and inter-module events.
    4. Draw C4 context and container diagrams for your current system in Structurizr DSL or Mermaid.
    5. Write ADRs for three past decisions in your project (for example database choice, monolith vs services, sync vs async integration).
