# Domain Modelling and Domain-Driven Design

## The problem

The word "account" means a login in the identity team, a billing entity in finance, and a company in sales. One shared `Account` class with 60 fields serves all three, and every change risks breaking someone. An order can be "paid" in the database but missing its payment ID, because nothing enforces the rule. Business experts describe "holds", "settlements" and "chargebacks", while the code says `status = 7`. Domain-driven design (DDD) gives practical tools for drawing boundaries around meaning and for making business rules explicit and enforced in code.

## First principle: model the business in code using the language of its experts, enforce invariants inside small consistency boundaries, and split the system where the meaning of words changes

## Ubiquitous language

Use the exact terms domain experts use, in conversation, documentation, code, database tables and APIs. If finance says "settlement", the class is `Settlement`, not `PaymentBatchRecord`. When a term is ambiguous, make the distinction explicit, for example `AuthorizationHold` versus `Capture`. Mismatched vocabulary is a constant source of bugs and slow conversations.

## Building blocks

### Value objects

A value object is defined entirely by its attributes, is immutable, and validates itself on creation. Two value objects with the same attributes are interchangeable.

```typescript
export class Money {
  private constructor(readonly minor: bigint, readonly currency: Currency) {}

  static of(minor: bigint, currency: Currency): Money {
    return new Money(minor, currency);
  }
  plus(o: Money): Money {
    this.assertSame(o);
    return new Money(this.minor + o.minor, this.currency);
  }
  minus(o: Money): Money {
    this.assertSame(o);
    return new Money(this.minor - o.minor, this.currency);
  }
  isNegative() { return this.minor < 0n; }
  equals(o: Money) { return this.minor === o.minor && this.currency === o.currency; }
  private assertSame(o: Money) {
    if (o.currency !== this.currency) throw new CurrencyMismatch(this.currency, o.currency);
  }
}

export class EmailAddress {
  private constructor(readonly value: string) {}
  static parse(raw: string): EmailAddress {
    const v = raw.trim().toLowerCase();
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(v)) throw new InvalidEmail(raw);
    return new EmailAddress(v);
  }
}
```

Once an `EmailAddress` exists, it is valid. Functions that take one never re-validate it, and currency errors become impossible to write by accident. Typed IDs (`OrderId`, `CustomerId` as branded types or records) prevent passing a customer ID where an order ID is expected.

### Entities

An entity has an **identity** that persists while its attributes change: an `Order` remains the same order as it moves from created to delivered. Its methods enforce its rules:

```typescript
export class Order {
  private constructor(
    readonly id: OrderId,
    private status: OrderStatus,
    private lines: OrderLine[],
    private payment: PaymentRef | null,
    private events: DomainEvent[] = [],
  ) {}

  static place(id: OrderId, lines: OrderLine[]): Order {
    if (lines.length === 0) throw new DomainError("an order needs at least one line");
    const order = new Order(id, "created", lines, null);
    order.events.push({ type: "OrderPlaced", orderId: id, total: order.total() });
    return order;
  }

  markPaid(payment: PaymentRef) {
    if (this.status !== "created") throw new DomainError(`cannot pay an order that is ${this.status}`);
    this.status = "paid";
    this.payment = payment;                     // invariant: paid ⇔ has payment, enforced in one place
    this.events.push({ type: "OrderPaid", orderId: this.id, payment });
  }

  total(): Money {
    return this.lines.reduce((sum, l) => sum.plus(l.subtotal()), Money.of(0n, this.lines[0].currency));
  }

  pullEvents(): DomainEvent[] { const e = this.events; this.events = []; return e; }
}
```

Compare this with an anemic model, where `order.setStatus("paid")` can be called from anywhere without a payment.

### Aggregates

An **aggregate** is a cluster of entities and value objects treated as one unit for data changes, with one **root** entity through which all modifications go. Its rules:

1. **Invariants that must hold immediately are enforced inside one aggregate.** Order lines and the order total belong in the same aggregate.
2. **Modify one aggregate per transaction.** Changes to other aggregates happen through domain events, with eventual consistency.
3. **Reference other aggregates by ID**, not by object reference (`customerId`, not `customer: Customer`).
4. **Keep aggregates small.** A `Customer` aggregate containing all orders ever placed would lock and load everything for every change.

Aggregates are the natural unit for repositories, optimistic locking (a `version` column per aggregate, Book 21, Chapter 5), and the transactional outbox. Choosing their boundaries is the most consequential modelling decision. Ask which rules must **never** be violated, even for a moment, and which may be temporarily inconsistent and repaired.

Example: "a customer's total unpaid orders must not exceed their credit limit."

- **Option A**: put the credit check inside a `CustomerCredit` aggregate that reserves credit, which serializes order placement per customer.
- **Option B**: check it asynchronously and cancel over-limit orders.

The business decides which is acceptable. That is a business question, not a technical one.

### Domain events

A domain event records something that happened that domain experts care about: `OrderPaid`, `ShipmentDispatched`, `CreditLimitExceeded`. Events decouple reactions from the action. Sending an email, updating loyalty points or starting fulfilment subscribe to `OrderPaid` instead of being called by it. Persist them with the aggregate in the same transaction (outbox) and publish them reliably (Book 22, Chapter 4).

### Repositories and domain services

- A **repository** gives collection-like access to aggregates (`findById`, `save`) and hides persistence. Define one per aggregate root, not per table.
- A **domain service** holds domain logic that does not belong to one entity, such as computing a transfer between two accounts or pricing with external tax rules. It is stateless and uses the ubiquitous language.
- An **application service** (use case) orchestrates a request: load aggregates, call domain methods, save, publish events. It contains no business rules itself.

```typescript
export class PayOrder {                           // application service
  constructor(private orders: OrderRepository, private gateway: PaymentGateway, private outbox: Outbox) {}

  async execute(cmd: { orderId: OrderId; token: string; idempotencyKey: string }) {
    const order = await this.orders.get(cmd.orderId);
    const result = await this.gateway.charge({
      amountCents: Number(order.total().minor), currency: order.total().currency,
      token: cmd.token, idempotencyKey: cmd.idempotencyKey });
    if (result.kind !== "approved") return result;
    order.markPaid({ reference: result.reference });                  // business rule inside the entity
    await this.orders.saveWithEvents(order, order.pullEvents());       // one transaction: state + outbox
    return result;
  }
}
```

## Strategic design: bounded contexts

A **bounded context** is a boundary within which a model and its language are consistent. Different contexts can model the same real-world thing differently, and they should:

| Context | "Product" means | Key data |
|---|---|---|
| Catalog | What customers browse | Title, description, images, attributes, categories |
| Pricing | Something with a price that varies | Base price, price lists, promotions, currency |
| Inventory | Physical stock units | SKU, warehouse, quantity on hand, reservations |
| Shipping | A parcel | Weight, dimensions, hazardous flags |

A single shared `Product` model with every field couples all four teams. With bounded contexts, each has its own model, its own storage, and an explicit translation at the boundaries, usually through a shared identifier (SKU).

Bounded contexts are the best candidates for **module boundaries** in a modular monolith and for **service boundaries** in microservices (Chapter 4). Teams often align with them (Conway's law).

### Context mapping

How contexts relate determines integration patterns:

| Relationship | Meaning |
|---|---|
| **Customer–supplier** | Downstream needs drive the upstream's roadmap |
| **Conformist** | Downstream adopts upstream's model as-is (common with big external platforms) |
| **Anti-corruption layer** | Downstream translates the upstream model into its own, protecting it (Chapter 2's adapter) |
| **Open host service + published language** | Upstream offers a stable, documented API/schema for many consumers |
| **Shared kernel** | Two contexts share a small model and coordinate changes (use sparingly) |
| **Separate ways** | No integration; duplicate instead |

### Subdomains: where to invest

| Subdomain | Definition | Strategy |
|---|---|---|
| **Core** | What differentiates the business (pricing engine for a marketplace, matching for a ride-hailing app) | Best engineers, careful modelling, build in-house |
| **Supporting** | Necessary and specific, but not differentiating (internal admin tools) | Simpler designs, sometimes outsourced |
| **Generic** | Solved problems (auth, payments processing, email, accounting) | Buy or use SaaS and open source |

Spending months building your own authentication or billing system, when neither is your differentiator, is a common strategic mistake.

## Discovering the domain

**Event storming** (Alberto Brandolini) is a workshop technique. Domain experts and engineers place orange sticky notes for domain events along a timeline ("Order Placed", "Payment Authorized", "Payment Captured", "Item Picked", "Shipment Dispatched"). Then they add:

- the commands that cause the events (blue);
- the actors (yellow);
- policies ("whenever payment is captured, then reserve stock");
- external systems;
- hotspots, meaning disagreements or unknowns.

Clusters of events reveal aggregates and bounded contexts. Disagreements reveal where language differs. Event storming can be done in a few hours, and it surfaces more design information than weeks of document review.

Other tools are **example mapping** (concrete examples for each rule, which become tests) and **domain storytelling**.

## When DDD is overkill

The tactical patterns (aggregates, repositories, domain events) pay off where business rules are complex and change often. For CRUD-heavy supporting areas, such as admin screens or simple settings, a straightforward data-centric design (controllers → SQL) is fine. Strategic DDD (bounded contexts, ubiquitous language, subdomains) is useful almost everywhere, because it is about meaning and boundaries rather than about classes.

!!! summary "Chapter summary"
    - Use the domain experts' language everywhere; make ambiguous terms explicit.
    - Value objects are immutable and self-validating (Money, EmailAddress, typed IDs); entities have identity and enforce their own rules.
    - Aggregates are consistency boundaries: immediate invariants inside one aggregate, one aggregate per transaction, references by ID, small size; other changes flow through domain events.
    - Repositories per aggregate root, stateless domain services for cross-entity logic, application services that orchestrate without business rules.
    - Bounded contexts give each part of the business its own consistent model; context maps choose integration patterns; invest most in core subdomains and buy generic ones.
    - Event storming and example mapping discover the domain quickly; tactical DDD is for complex rules, not CRUD.

!!! exercise "Exercises"
    1. Replace primitive strings and numbers in one module with value objects (Money, Email, typed IDs) and count the bugs or checks this removes.
    2. Identify an invariant in your system that is enforced in several services or handlers and move it into one entity method.
    3. Choose aggregate boundaries for an order system with inventory reservations and customer credit limits, and justify which invariants are immediate and which are eventual.
    4. Map the bounded contexts and their relationships for an e-commerce or ride-hailing business; mark core, supporting and generic subdomains.
    5. Run a one-hour event-storming session (even alone) for a checkout flow and turn the hotspots into questions for domain experts.
