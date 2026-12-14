# Design Principles: Complexity, Coupling, Cohesion and Information Hiding

## The problem

In the first month of a project, any design works. By year three, adding a discount type touches 14 files, a change in billing breaks notifications, and nobody dares to modify the `OrderManager` class with 6,000 lines. The cost of software is mostly the cost of **changing** it, and design is the set of decisions that determines that cost. Senior engineers are distinguished less by knowing patterns than by recognizing which structures will make future changes cheap or expensive.

## First principle: good design minimizes the amount of code and knowledge involved in each likely change — by grouping what changes together, separating what changes independently, and hiding decisions behind stable interfaces

## Complexity

John Ousterhout (*A Philosophy of Software Design*) defines complexity as anything in the structure of a system that makes it hard to understand and modify. It shows up as:

| Symptom | Example |
|---|---|
| **Change amplification** | Changing the date format requires editing 40 templates |
| **Cognitive load** | To call `createOrder` correctly you must know to call `validateCart`, `lockInventory` and `initPaymentContext` first, in that order |
| **Unknown unknowns** | It is not obvious which code must change, or what a change might break |

Its two root causes are **dependencies** (code that cannot be understood or changed in isolation) and **obscurity** (important information that is not obvious). Every principle in this chapter reduces one of these.

## Coupling and cohesion

**Coupling** measures how much one module depends on the internals of another. **Cohesion** measures how strongly the elements inside one module belong together. You want **low coupling and high cohesion**: a change should be local to one module.

Forms of coupling, from worst to most acceptable:

| Coupling | Example | Why it hurts |
|---|---|---|
| Content | Module A modifies B's private fields via reflection or shared memory | Any internal change in B breaks A |
| Common (global) | Many modules read and write a global mutable `config` or a shared database table | Changes ripple unpredictably; hard to test |
| Control | `render(data, mode = 3)`, where 3 means "print without header, compact" | Caller knows the callee's internal branches |
| Stamp | Passing a whole `User` object when only the email is needed | Depends on structure it does not use |
| Data | Passing only the values needed (`sendEmail(address, subject, body)`) | Minimal |
| Message | Communication through events or messages with an agreed schema | Minimal at run time; needs schema discipline |

**Temporal coupling** (things must happen in a specific order) and **deployment coupling** (services that must be released together) are the forms that hurt most in distributed systems.

Cohesion example:

```text
utils/
  helpers.ts      formatDate(), calculateTax(), retryFetch(), slugify(), parseCsv()   ← low cohesion: unrelated reasons to change
billing/
  tax.ts          taxRateFor(region), applyTax(lines, region), TaxExemption     ← high cohesion: one concept
```

A `utils` or `common` module that everything imports is a warning sign. It changes for every reason and couples everything to everything.

## Information hiding and deep modules

David Parnas (1972) proposed decomposing systems by **design decisions likely to change**, hiding each decision inside a module behind an interface that does not reveal it. The decision might be a data format, an algorithm, a storage engine or a third-party API.

Ousterhout's corollary is to prefer **deep modules**: a simple interface over a large amount of functionality. Shallow modules have interfaces almost as complex as their implementations.

```typescript
// shallow: the caller must understand and orchestrate everything
const file = fs.openSync(path, "r");
const buffer = Buffer.alloc(stat.size);
fs.readSync(file, buffer, 0, stat.size, 0);
fs.closeSync(file);
const text = new TextDecoder("utf-8").decode(buffer);

// deep: one call hides buffering, encoding, errors and cleanup
const text = await fs.promises.readFile(path, "utf8");
```

Unix file I/O is the classic deep module. Five calls (`open`, `read`, `write`, `lseek`, `close`) hide disk layouts, caching, scheduling, permissions, devices and network file systems (Book 17).

Applying it to application code:

```typescript
// leaks the decision "we store money as floats in a JSON column"
interface OrderRepo {
  getRaw(id: string): Promise<{ data: string }>;
}

// hides storage format and mapping; callers work with domain types
interface OrderRepository {
  findById(id: OrderId): Promise<Order | null>;
  save(order: Order): Promise<void>;
}
```

**Information leakage** happens when one decision is reflected in several modules. For example, the CSV column order might be known by both the exporter and the importer, or the retry policy hard-coded in every caller. Find each such decision and give it one home.

## Abstraction and its costs

An **abstraction** is a simplified view that omits details. A good one omits details that callers do not need, and a bad one omits details they do need. Joel Spolsky's "Law of Leaky Abstractions" says that all non-trivial abstractions leak. ORMs hide SQL until you hit the N+1 problem (Book 26, Chapter 6), and RPC frameworks make remote calls look local until the network fails (Book 22).

Rules of thumb:

- Do not abstract until you have **three** concrete cases ("rule of three"). A premature abstraction built from one example encodes the wrong axis of variation.
- **Duplication is cheaper than the wrong abstraction** (Sandi Metz). If a shared function accumulates boolean flags for each caller (`format(x, isInvoice, skipTax, legacyMode)`), inline it back into its callers and re-extract along the real seams.
- Make abstractions honest about cost and failure. An interface whose method performs network I/O should be async and return typed errors, not look like a field access.

## SOLID, with concrete examples

SOLID (Robert C. Martin) packages several of these ideas for object-oriented code. Each principle is useful when applied to an actual change, and harmful when applied as ritual.

### Single Responsibility Principle

"A module should have one reason to change": one **actor** or source of change.

```java
// two reasons to change: pricing rules (sales team) and PDF layout (finance team)
class Invoice {
    Money total() { ... }
    byte[] renderPdf() { ... }
}
// split by reason for change
class Invoice { Money total() { ... } }
class InvoicePdfRenderer { byte[] render(Invoice invoice) { ... } }
```

### Open–Closed Principle

"Open for extension, closed for modification." New behaviour should be added by adding code, not by editing a central `switch` in many places.

```typescript
// every new payment method edits this function (and the 5 others like it)
function fee(method: string, amount: number) {
  if (method === "card") return amount * 0.02;
  if (method === "upi") return 0;
  if (method === "wallet") return amount * 0.01;
  throw new Error("unknown method");
}

// each method is a separate implementation; adding one does not modify existing code
interface PaymentMethod {
  fee(amount: Money): Money;
  authorize(req: AuthRequest): Promise<AuthResult>;
}
const methods: Record<string, PaymentMethod> = { card: new Card(), upi: new Upi(), wallet: new Wallet() };
```

There is a counterpoint. With a **closed** set of variants and many operations over them, a sealed type with exhaustive `switch` (Book 26, Chapter 1) is better: the compiler tells you every place that needs updating. This is the **expression problem**. Polymorphism makes adding types easy and adding operations hard, and pattern matching does the opposite. Choose based on which axis changes more often.

### Liskov Substitution Principle

Subtypes must be usable wherever their base type is expected **without surprising the caller**: no stronger preconditions, no weaker postconditions, no new exceptions.

```java
class Rectangle { void setWidth(int w); void setHeight(int h); int area(); }
class Square extends Rectangle {              // setWidth also changes height
    @Override void setWidth(int w) { super.setWidth(w); super.setHeight(w); }
}
void stretch(Rectangle r) { r.setWidth(10); r.setHeight(5); assert r.area() == 50; }   // fails for Square
```

Real-world LSP violations include:

- a read-only `List` implementation that throws on `add` (Java's `List.of` does exactly this, a documented compromise);
- a cache that implements `Repository` but returns stale data where callers assume fresh data;
- a "null object" that silently drops writes that callers expect to persist.

### Interface Segregation Principle

Clients should not depend on methods they do not use. A 40-method `UserService` interface forces every fake in tests to implement all 40, and couples unrelated clients. Split it by client need, for example into `UserLookup`, `UserRegistration` and `UserAdmin`. In TypeScript and Go, define small interfaces **at the consumer**:

```go
// the consumer declares only what it needs; any type with this method satisfies it
type OrderLoader interface {
    Load(ctx context.Context, id string) (Order, error)
}
func ShipOrder(ctx context.Context, loader OrderLoader, id string) error { ... }
```

### Dependency Inversion Principle

High-level policy should not depend on low-level details. Both should depend on abstractions owned by the high-level side.

```text
without DIP:  CheckoutService ──► PostgresOrderTable, StripeHttpClient     (business logic imports infrastructure)
with DIP:     CheckoutService ──► OrderRepository, PaymentGateway (interfaces in the domain)
              PostgresOrderRepository, StripePaymentGateway ──► implement them (infrastructure depends on domain)
```

DIP is the foundation of hexagonal and clean architecture (Chapter 4). It makes business logic testable with in-memory fakes, and lets you replace infrastructure without touching it.

## Other principles worth naming

| Principle | Meaning | Caveat |
|---|---|---|
| **DRY** (Don't Repeat Yourself) | Every piece of **knowledge** has one authoritative representation | About knowledge, not text: two identical-looking functions that change for different reasons are not duplication |
| **KISS** | Prefer the simplest design that works | Simple ≠ easy: a simple design may take more thought |
| **YAGNI** | Do not build for hypothetical future requirements | Does not apply to decisions that are expensive to reverse (data models, public APIs, security) |
| **Law of Demeter** | Talk to immediate collaborators, not strangers: avoid `order.getCustomer().getAddress().getCity().getTaxZone()` | Data structures (DTOs, records) are exempt; it applies to objects with behaviour |
| **Tell, don't ask** | Ask objects to do work instead of extracting their state and deciding outside | |
| **Composition over inheritance** | Build behaviour by combining objects, not deep class trees | Inheritance is fine for genuine is-a relations with a stable base |
| **Make illegal states unrepresentable** | Use types so invalid combinations cannot be constructed | Sealed types, value objects, non-empty lists |
| **Functional core, imperative shell** | Pure functions for decisions; a thin outer layer performs I/O | Makes most logic trivially testable |

### Functional core, imperative shell: an example

```typescript
// pure core: no I/O, deterministic, easy to test exhaustively
export function decideRefund(order: Order, request: RefundRequest, now: Date): RefundDecision {
  if (order.status !== "delivered") return { kind: "rejected", reason: "not delivered" };
  const days = (now.getTime() - order.deliveredAt.getTime()) / 86_400_000;
  if (days > 30) return { kind: "rejected", reason: "outside 30-day window" };
  const amount = Math.min(request.amountCents, order.paidCents - order.refundedCents);
  return amount > 0 ? { kind: "approved", amountCents: amount } : { kind: "rejected", reason: "nothing to refund" };
}

// imperative shell: loads data, calls the core, performs effects
export async function handleRefund(req: RefundRequest) {
  const order = await orders.findById(req.orderId);
  const decision = decideRefund(order, req, clock.now());
  if (decision.kind === "approved") {
    await payments.refund(order.paymentId, decision.amountCents);
    await orders.recordRefund(order.id, decision.amountCents);
  }
  return decision;
}
```

The core function takes the current time as a parameter instead of reading the clock, so tests cover every rule without mocks.

## Design is about trade-offs, documented

No principle is absolute. SRP can fragment code into hundreds of tiny classes, and DRY can create coupling across services. Experienced engineers state the trade-off explicitly:

> "We accept duplicating the address validation in the mobile app and the API, because coupling their release cycles would cost more than the duplication."

Record such decisions in **Architecture Decision Records** (Chapter 4).

!!! summary "Chapter summary"
    - Complexity appears as change amplification, cognitive load and unknown unknowns, caused by dependencies and obscurity.
    - Aim for low coupling (prefer data and message coupling; avoid content, global, control and temporal coupling) and high cohesion (group by reason to change; distrust `utils`).
    - Hide design decisions likely to change behind deep modules with simple interfaces; avoid information leakage.
    - Abstract after three cases; duplication is cheaper than the wrong abstraction; abstractions leak, so make costs visible.
    - SOLID applied to real changes: one reason to change, extension without modification (or sealed types for closed sets — the expression problem), substitutable subtypes, client-specific interfaces, dependencies pointing toward policy.
    - DRY is about knowledge; YAGNI except for hard-to-reverse decisions; Law of Demeter, composition, illegal states unrepresentable, functional core with imperative shell.

!!! exercise "Exercises"
    1. Pick a module in a codebase you know and list the design decisions it hides and the ones it leaks.
    2. Find a function with boolean flag parameters, inline it into its callers, and re-extract along the actual variations.
    3. Refactor a `switch` over payment types into polymorphic implementations, then rewrite it as a sealed type with exhaustive pattern matching; list which future changes each version makes easier.
    4. Rewrite an I/O-heavy business function as a pure core plus imperative shell and write table-driven tests for the core.
    5. Write an ADR for a past design decision in your project, including the alternatives considered and consequences.
