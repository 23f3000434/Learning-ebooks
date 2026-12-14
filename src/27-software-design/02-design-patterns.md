# Design Patterns in Modern Code

## The problem

The 1994 "Gang of Four" book catalogued 23 patterns, and interviews still ask about them. Yet many codebases misuse them: an `AbstractSingletonProxyFactoryBean` hierarchy where a function would do, or a Visitor where a `switch` over a sealed type is clearer. Patterns are worth knowing because they name recurring solutions and their trade-offs, and because frameworks are built from them: Spring, React, Express middleware, Kafka clients. You should be able to recognize them in libraries, apply the few that matter often, and know when a language feature has replaced one.

## First principle: a pattern is a named solution to a recurring design problem in a given context; use one when you have its problem, and prefer the simplest form your language allows — often a function, an interface or a sealed type

## Creational patterns

### Factory functions and factory methods

Encapsulate **which** concrete type to create and how to build it.

```typescript
interface Storage {
  put(key: string, data: Uint8Array): Promise<void>;
  get(key: string): Promise<Uint8Array | null>;
}

function createStorage(config: StorageConfig): Storage {
  switch (config.kind) {
    case "s3":    return new S3Storage(new S3Client({ region: config.region }), config.bucket);
    case "gcs":   return new GcsStorage(config.bucket);
    case "local": return new LocalDiskStorage(config.directory);
  }
}
```

Callers depend on `Storage`, and the configuration decides the implementation. Static factory methods (`Duration.ofSeconds(5)`, `List.of(...)`, `Money.ofCents(1999, "INR")`) have names, can return cached instances or subtypes, and can validate their arguments.

### Builder

Builds objects with many optional parameters, or objects that must be valid once constructed.

```java
HttpRequest request = HttpRequest.newBuilder()
        .uri(URI.create("https://api.example.com/orders"))
        .timeout(Duration.ofSeconds(2))
        .header("Content-Type", "application/json")
        .POST(HttpRequest.BodyPublishers.ofString(json))
        .build();                                   // immutable request; validation happens here
```

In TypeScript and Python, an options object with defaults (`createClient({ timeoutMs: 2000 })`) or keyword arguments usually replaces builders. Test-data builders (`anOrder().withStatus(PAID).withLines(3).build()`) make tests readable.

### Singleton, and why to avoid it

A singleton guarantees one instance with global access. The single instance is often fine: a connection pool or a configured HTTP client should be shared. The **global access** is the problem, because it creates hidden dependencies, shared mutable state and code that is hard to test. Create one instance at startup in the composition root and pass it explicitly, or let a DI container manage it (Spring beans are singletons by default without being global variables).

### Dependency injection

Dependency injection is not a GoF pattern, but it is the most important creational technique in modern code. Objects receive their dependencies instead of constructing them.

```typescript
// composition root: the only place that knows concrete classes
const db = new PgPool(config.databaseUrl);
const orders = new PgOrderRepository(db);
const payments = new StripeGateway(config.stripeKey, { timeoutMs: 3000 });
const checkout = new CheckoutService(orders, payments, systemClock);
app.post("/checkout", checkoutHandler(checkout));

// test: inject fakes
const checkout = new CheckoutService(new InMemoryOrders(), new FakeGateway({ decline: true }), fixedClock("2026-01-01"));
```

## Structural patterns

### Adapter

An adapter converts one interface into the one your code expects. Use one at every boundary with a third-party API, so that vendor types do not spread through your code.

```typescript
interface PaymentGateway {
  charge(req: { amountCents: number; currency: string; token: string; idempotencyKey: string }): Promise<ChargeResult>;
}

class StripeGateway implements PaymentGateway {
  constructor(private stripe: Stripe) {}
  async charge(req) {
    try {
      const intent = await this.stripe.paymentIntents.create(
        { amount: req.amountCents, currency: req.currency.toLowerCase(), payment_method: req.token, confirm: true },
        { idempotencyKey: req.idempotencyKey });
      return { kind: "approved", reference: intent.id };
    } catch (e) {
      if (e instanceof Stripe.errors.StripeCardError) return { kind: "declined", reason: e.code ?? "card_error" };
      throw new GatewayUnavailable("stripe", { cause: e });
    }
  }
}
```

Switching providers or adding a second one means writing another adapter. The domain logic and tests stay unchanged. Domain-driven design calls this the **anti-corruption layer** (Chapter 3).

### Decorator

A decorator wraps an object that has the same interface and adds behaviour such as caching, retries, metrics, logging or authorization.

```typescript
class TimedGateway implements PaymentGateway {
  constructor(private inner: PaymentGateway, private metrics: Metrics) {}
  async charge(req) {
    const start = performance.now();
    try { return await this.inner.charge(req); }
    finally { this.metrics.histogram("payment_charge_ms", performance.now() - start); }
  }
}

const gateway = new TimedGateway(new RetryingGateway(new StripeGateway(stripe), { attempts: 3 }), metrics);
```

Decorators compose without changing the wrapped class. Java I/O streams (`new BufferedReader(new InputStreamReader(socket.getInputStream()))`), HTTP middleware and Spring's proxies (Book 26, Chapter 6) are decorators.

### Facade

A facade gives one simple interface over a complicated subsystem. For example, `checkout.placeOrder(cart)` coordinates inventory, pricing, payment and notification modules. It is useful at module boundaries. Be careful that it does not become a god object that does everything.

### Proxy

A proxy has the same interface as the real object and controls access to it: lazy loading (Hibernate entity proxies), remote calls (gRPC stubs), access control, or caching. It differs from a decorator in intent, controlling access rather than adding behaviour, and the structure is often identical.

### Composite

A composite treats individual objects and groups of objects uniformly through a tree. Examples are UI component trees, file systems, organization hierarchies and pricing rules made of sub-rules. React's component tree is a composite.

## Behavioural patterns

### Strategy

A strategy is a family of interchangeable algorithms selected at run time. In modern languages, it is often just a function:

```typescript
type ShippingCost = (order: Order) => Money;

const standard: ShippingCost = o => o.weightKg <= 5 ? money(49) : money(49 + (o.weightKg - 5) * 10);
const express: ShippingCost  = o => money(149 + o.weightKg * 20);
const freeOverThreshold = (inner: ShippingCost, threshold: Money): ShippingCost =>
  o => o.subtotal.gte(threshold) ? money(0) : inner(o);

const strategies: Record<ShippingTier, ShippingCost> = {
  standard: freeOverThreshold(standard, money(999)),
  express,
};
```

### Observer and publish/subscribe

When a subject changes, its subscribers are notified. In process, this covers event emitters, React state subscriptions, RxJS observables and DOM events. Across services, it is publish/subscribe through message brokers (Book 22, Chapter 6).

Pitfalls:

- **Memory leaks** from subscriptions that are never removed (Book 25, Chapter 7).
- **Unclear control flow**, where nobody knows what happens when an event fires.
- **Synchronous observers** that throw, or run slowly, inside the publisher's transaction.
- Ordering assumptions between subscribers.

### Command

A command represents a request as an object. That makes it possible to queue, log, retry, undo or send the request elsewhere. Examples are job queue messages (`{ type: "SendInvoiceEmail", invoiceId, attempt }`), undo stacks in editors, Redux actions, and CQRS commands (Chapter 4).

### Template method, and hooks

A template method fixes the skeleton of an algorithm in a base class and lets subclasses fill in steps. This is inheritance-based and is often better expressed by passing functions (strategy) or by lifecycle hooks, as frameworks do: JUnit's `@BeforeEach`, React's `useEffect`, Spring's `ApplicationRunner`.

### Chain of responsibility and middleware

A request passes through a chain of handlers, and each one can handle it, change it, or pass it on. HTTP middleware is the dominant modern form:

```typescript
app.use(requestId());          // add X-Request-Id
app.use(logger());             // log each request
app.use(rateLimit({ rpm: 600 }));
app.use(authenticate());       // may short-circuit with 401
app.post("/orders", validate(orderSchema), createOrder);
```

Servlet filters, gRPC interceptors and Axios interceptors follow the same pattern.

### State

Behaviour depends on an object's state, and transitions are explicit. Model workflows such as orders, payments and subscriptions as **explicit state machines** rather than scattered `if (status == ...)` checks:

```typescript
type OrderState = "created" | "paid" | "shipped" | "delivered" | "cancelled" | "refunded";

const transitions: Record<OrderState, Partial<Record<OrderEvent, OrderState>>> = {
  created:   { pay: "paid", cancel: "cancelled" },
  paid:      { ship: "shipped", cancel: "cancelled" },      // cancelling a paid order triggers a refund
  shipped:   { deliver: "delivered" },
  delivered: { refund: "refunded" },
  cancelled: {},
  refunded:  {},
};

function apply(state: OrderState, event: OrderEvent): OrderState {
  const next = transitions[state][event];
  if (!next) throw new InvalidTransition(state, event);
  return next;
}
```

A transition table documents the workflow, rejects illegal transitions in one place, and can be tested exhaustively. Libraries such as XState (frontend) and workflow engines such as Temporal, Step Functions and Camunda extend this to long-running processes.

### Iterator and visitor

Iterators are built into every language now (`for...of`, generators, Java streams). Visitor, which adds operations to a class hierarchy without modifying it, is largely replaced by pattern matching over sealed types or discriminated unions. Compilers still use visitors over ASTs when their language lacks pattern matching.

### Specification and rules

The specification pattern expresses business rules as composable predicates (`isPremium.and(hasNoOverdueInvoices)`). For rules that business users must change without deployments, use rule tables or an embedded expression language (CEL, Book 25, Chapter 4) instead of code.

## Patterns for resilience and integration

These are covered in depth in Books 06 and 22. A short catalogue of patterns every backend engineer should be able to name and implement:

| Pattern | Problem |
|---|---|
| Retry with exponential backoff and jitter | Transient failures |
| Timeout | Unbounded waits |
| Circuit breaker | Hammering a failing dependency |
| Bulkhead | One dependency exhausting shared resources |
| Idempotency key | Retries causing duplicate effects |
| Transactional outbox | Atomically updating a database and publishing an event |
| Saga | Multi-service business transactions without 2PC |
| Cache-aside, write-through | Read load and latency |
| Rate limiter (token bucket) | Protecting capacity and fairness |

## Anti-patterns

| Anti-pattern | Symptom | Remedy |
|---|---|---|
| **God object** | `OrderManager` with 6,000 lines and 80 dependencies | Split by responsibility and by subdomain |
| **Anemic domain model** | Entities are bags of getters/setters; all logic lives in `*Service` classes that manipulate them | Move behaviour and invariants into domain objects (Chapter 3) |
| **Primitive obsession** | `string` for emails, IDs, currency; `number` for money | Value types (`Email`, `OrderId`, `Money`) with validation |
| **Shotgun surgery** | One change edits many files across modules | Co-locate what changes together |
| **Feature envy** | A method uses another object's data more than its own | Move it to that object |
| **Speculative generality** | Interfaces with one implementation "for the future", plugin systems nobody uses | Delete; add when needed |
| **Boolean parameters / flag arguments** | `send(msg, true, false)` | Separate functions or an options object with names |
| **Distributed monolith** | Microservices that must be deployed together and call each other synchronously in chains | Re-draw boundaries or merge (Chapter 4) |
| **Golden hammer** | Kafka/Kubernetes/microservices for every problem | Choose by requirements |

!!! summary "Chapter summary"
    - Patterns name recurring solutions; use them when you have their problem, in the simplest form the language allows.
    - Creational: factories and static factories, builders (or options objects), dependency injection with a composition root; avoid global singletons.
    - Structural: adapters/anti-corruption layers at vendor boundaries, decorators for cross-cutting behaviour, facades at module boundaries, proxies for access control, composites for trees.
    - Behavioural: strategies as functions, observers with lifecycle care, commands as messages, middleware chains, explicit state machines, pattern matching instead of visitors, rule tables or expression languages for business rules.
    - Know the resilience and integration patterns by name and the anti-patterns by symptom.

!!! exercise "Exercises"
    1. Wrap a third-party SDK you use behind an adapter interface and write the same tests against a fake implementation.
    2. Add timing, retry and caching to a repository using three decorators, and show that ordering the decorators differently changes behaviour.
    3. Replace scattered status checks for a subscription lifecycle with an explicit state-transition table and exhaustive tests.
    4. Identify five patterns in a framework you use daily (for example Express, Spring or React) and explain what problem each solves there.
    5. Find an anemic domain model in a codebase and move one invariant from a service class into the entity or a value object.
