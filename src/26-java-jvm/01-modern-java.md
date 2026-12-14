# Modern Java: The Language from Java 8 to Java 25

## Where we are

Book 25 explained how languages are implemented in general: bytecode, virtual machines, JIT compilation and garbage collection. This book applies all of it to the most widely used managed runtime in industry: Java on the JVM. It covers the modern language, how the JVM loads and runs code, concurrency including virtual threads (Book 23, Chapter 5), the HotSpot JIT and garbage collectors, profiling, and running Spring Boot in production. It starts with the language as it is today, which differs greatly from the Java 8 many tutorials teach.

How this book is built:

- Chapter 1: modern Java, from Java 8 to Java 25.
- Chapter 2: inside the JVM (class loading, bytecode, memory areas, object layout).
- Chapter 3: Java concurrency (memory model, java.util.concurrent, virtual threads).
- Chapter 4: the HotSpot JIT, GC tuning and memory problems.
- Chapter 5: profiling and benchmarking (JFR, async-profiler, JMH).
- Chapter 6: Spring Boot internals and running Java in production.

Ideas this chapter uses:

- **Static typing and generics**: types checked at compile time, with type parameters (Book 25, Chapter 3).
- **Algebraic data types**: types built as "one of these variants" with fields, checked exhaustively (Book 24, Chapter 5 used Rust enums).
- **Immutability**: values that cannot change after creation, safe to share between threads (Book 23, Chapter 1).

## The problem

Much Java written today still looks like Java 8: mutable beans with getters and setters, `instanceof` followed by casts, `null` checks everywhere, thread pools sized by guesswork. Java has changed more since 2017 than in the decade before. Records, sealed types, pattern matching, text blocks, `var`, virtual threads and the new collection and stream APIs make code shorter and safer. Interviews at companies that run on Java, and the codebases themselves, expect fluency in this modern language.

## First principle: modern Java models data as immutable values with closed sets of variants, and lets the compiler check that every case is handled

## The release model

Since Java 9, a new feature release ships every six months (March and September). Every two years one is a **long-term support (LTS)** release: 11 (2018), 17 (2021), 21 (2023), 25 (2025). Production systems should run an LTS release; libraries usually target the oldest LTS their users still run. Features arrive first as **previews** (enabled with `--enable-preview`), are refined, then become final.

Distributions: Oracle JDK, Eclipse Temurin (Adoptium), Amazon Corretto, Azul Zulu, Microsoft Build of OpenJDK, Red Hat — all built from OpenJDK source. Manage versions with SDKMAN (`sdk install java 25-tem`) or your OS package manager.

| Release | Language and library features worth knowing |
|---|---|
| 8 | Lambdas, streams, `Optional`, `java.time`, default methods |
| 9–11 | Modules (JPMS), `var` (10), `List.of`/`Map.of`, HTTP client (11), `String.isBlank/strip/lines` |
| 14–17 | Switch expressions, text blocks, records, `instanceof` patterns, sealed classes |
| 21 | Pattern matching for `switch`, record patterns, **virtual threads**, sequenced collections |
| 22–25 | Unnamed variables `_`, stream gatherers (24), scoped values (25), module imports, compact source files with instance `main` (25), flexible constructor bodies (25), compact object headers (25) |

## Records

A **record** is a transparent, immutable carrier of data. The compiler generates the constructor, accessors, `equals`, `hashCode` and `toString`.

```java
public record Money(long cents, String currency) {
    public Money {                                   // compact canonical constructor: validation
        if (cents < 0) throw new IllegalArgumentException("negative amount");
        Objects.requireNonNull(currency);
    }
    public Money plus(Money other) {
        if (!currency.equals(other.currency)) throw new IllegalArgumentException("currency mismatch");
        return new Money(cents + other.cents, currency);
    }
}

var a = new Money(1999, "INR");
var b = new Money(1999, "INR");
a.equals(b);          // true — value semantics
a.cents();            // 1999 — accessor named after the component, no "get" prefix
a.toString();         // Money[cents=1999, currency=INR]
```

Points that matter in practice:

- Fields are `final`, but **shallow**: a record holding a `List` can still have that list mutated. Copy defensively (`items = List.copyOf(items);` in the compact constructor).
- Records cannot extend classes (they implicitly extend `java.lang.Record`) but can implement interfaces.
- Jackson (2.12+), JPA projections and most frameworks support records. JPA **entities** should not be records: entities need mutable state, a no-argument constructor and proxies.
- Use them for DTOs, value objects, compound map keys, and multiple return values.

!!! challenge "Checkpoint: model with records and sealed types"
    Model a payment result as a sealed interface with records `Success(String id)`, `Declined(String reason)` and `Error(Exception e)`, and handle it with a `switch` using record patterns and no `default`. You are ready to continue if adding a fourth variant makes the compiler report the unhandled case.

## Sealed types and algebraic data types

A **sealed** interface or class lists exactly which types may implement or extend it:

```java
public sealed interface PaymentResult
        permits Approved, Declined, RequiresAction {}

public record Approved(String transactionId, Money amount) implements PaymentResult {}
public record Declined(String reason, boolean retryable) implements PaymentResult {}
public record RequiresAction(String redirectUrl) implements PaymentResult {}
```

Sealed interfaces plus records give Java **algebraic data types**: a value is exactly one of a closed set of shapes, each carrying its own data. This replaces nullable fields that are only valid in some states ("`transactionId` is set only if `status == APPROVED`") and catches missing cases at compile time.

## Pattern matching

### `instanceof` patterns

```java
// before
if (obj instanceof String) {
    String s = (String) obj;
    use(s.length());
}
// Java 16+
if (obj instanceof String s && !s.isBlank()) {
    use(s.length());
}
```

### `switch` with patterns, record deconstruction and exhaustiveness

```java
String describe(PaymentResult result) {
    return switch (result) {
        case Approved(var id, Money(var cents, var cur)) when cents > 1_000_000
                -> "large payment " + id + " for " + cents / 100 + " " + cur;
        case Approved(var id, var amount)       -> "approved " + id;
        case Declined(var reason, var retryable) when retryable -> "retry later: " + reason;
        case Declined(var reason, var _)        -> "declined: " + reason;
        case RequiresAction(var url)            -> "redirect to " + url;
    };                                           // no default: the compiler checks all permitted types are covered
}
```

If someone adds `record Pending(...) implements PaymentResult` to the `permits` list, every `switch` without a `default` stops compiling until it handles `Pending`. That compile error is the main benefit. Avoid adding `default` branches to switches over sealed types, because a `default` hides this check.

Other details:

- **Guards** (`when`) refine a case.
- `case null` is allowed. Without it, a `switch` throws `NullPointerException` on `null`, as before.
- Order matters: put more specific patterns first. The compiler rejects a case that an earlier case already covers ("dominated").
- `_` (Java 22) marks components you ignore.

## Text blocks, `var` and other conveniences

```java
String query = """
        SELECT id, total
        FROM orders
        WHERE customer_id = ?
          AND created_at > now() - interval '30 days'
        """;                                    // incidental indentation stripped; trailing newline included

var orders = new ArrayList<Order>();            // local type inference; the static type is still ArrayList<Order>
for (var entry : totals.entrySet()) { ... }
```

`var` reduces noise when the type is obvious from the right-hand side. Avoid it when the type is not visible (`var x = service.process();`) because readers then cannot see the type.

Helper APIs worth knowing:

- `List.of`, `Set.of` and `Map.of` create **unmodifiable** collections that reject `null`.
- `Collectors.toUnmodifiableList()` and `Stream.toList()` (16) collect into unmodifiable lists.
- `String.formatted`, `repeat`, `strip` and `lines`.
- `Objects.requireNonNullElse`.
- `HexFormat`.
- `Math.clamp` (21).
- **Sequenced collections** (21): `getFirst()`, `getLast()` and `reversed()` on `List`, `Deque`, `LinkedHashSet` and `LinkedHashMap`.

## Streams, and where they cost

```java
Map<String, Long> revenueByCountry = orders.stream()
        .filter(o -> o.status() == Status.PAID)
        .collect(Collectors.groupingBy(Order::country,
                 Collectors.summingLong(Order::totalCents)));
```

Streams are lazy pipelines. Each element flows through all stages one at a time, and nothing runs until a terminal operation (`collect`, `toList`, `forEach`, `reduce`) is called.

Performance and correctness notes:

- For small collections, a stream costs a few extra object allocations and lambda calls. The JIT usually inlines them. In very hot paths, measure against a plain loop with JMH (Chapter 5).
- Boxing is the real cost. `Stream<Integer>` allocates objects, while `IntStream`, `LongStream` and `mapToLong` avoid them.
- `parallel()` uses the common ForkJoinPool. It is only worth it for large, CPU-bound, easily split work such as arrays and `ArrayList`. Never use it for I/O or tiny inputs, and never inside a server request path where the common pool is shared.
- Lambdas must not mutate shared state. Use collectors instead.
- **Gatherers** (Java 24) add custom intermediate operations, such as `windowFixed`, `windowSliding`, `fold`, `scan` and `mapConcurrent`:

```java
List<List<Integer>> windows = Stream.of(1, 2, 3, 4, 5)
        .gather(Gatherers.windowFixed(2))
        .toList();                              // [[1, 2], [3, 4], [5]]
```

## Optional and null handling

`Optional<T>` is designed for **return values** that may be absent. Do not use it for fields, parameters or collections.

```java
Optional<User> findByEmail(String email);

String name = repo.findByEmail(email)
        .map(User::displayName)
        .orElse("guest");

User user = repo.findByEmail(email)
        .orElseThrow(() -> new NotFoundException("no user " + email));
```

Calling `get()` without checking defeats the purpose. Static nullness annotations go further: JSpecify `@Nullable` and `@NullMarked`, checked by NullAway or IntelliJ. They catch null bugs at build time across a codebase, and Spring Framework 7 adopted JSpecify.

## Exceptions

Java distinguishes **checked** exceptions (subclasses of `Exception`, which the compiler forces you to catch or declare) from **unchecked** ones (`RuntimeException`, `Error`).

Modern practice:

- Use unchecked exceptions for programming errors and unrecoverable conditions.
- Represent expected domain outcomes as values (sealed result types, as above) rather than exceptions.
- Wrap checked exceptions from low-level APIs at layer boundaries, preserving the cause: `throw new StorageException("write failed for " + key, e);`.
- Always use **try-with-resources** for anything `AutoCloseable` (streams, JDBC connections, locks wrapped in closeable helpers). Exceptions thrown on close are attached as **suppressed** exceptions, not lost.

```java
try (var conn = dataSource.getConnection();
     var stmt = conn.prepareStatement("SELECT total FROM orders WHERE id = ?")) {
    stmt.setLong(1, id);
    try (var rs = stmt.executeQuery()) {
        return rs.next() ? rs.getLong(1) : 0L;
    }
}                                               // closed in reverse order, even on exceptions
```

Common bugs: catching `Exception` and logging without rethrowing; swallowing `InterruptedException` instead of restoring the flag (`Thread.currentThread().interrupt()`) — Chapter 3; creating exceptions in hot paths for control flow, which is expensive because filling the stack trace costs microseconds.

## Equality, hashing and immutability

- `==` compares references; `equals` compares values. `Integer` caches −128 to 127, so `Integer.valueOf(127) == Integer.valueOf(127)` is true but `Integer.valueOf(128) == Integer.valueOf(128)` is false: a classic interview and production bug.
- Whenever you override `equals`, override `hashCode` consistently. Objects used as `HashMap` keys must not change their hashed fields while inside the map, or lookups silently fail. Records solve both problems.
- `BigDecimal` for money: `new BigDecimal("0.1")` is exact but `new BigDecimal(0.1)` is not; `equals` compares scale (`2.0` ≠ `2.00`) while `compareTo` does not. Or store integer minor units (paise, cents) as `long`, as `Money` does above.
- Strings are immutable. Concatenating in a loop with `+=` creates a new string each time (O(n²) copying); use `StringBuilder`. A single expression like `"a" + b + "c"` is compiled efficiently (with `invokedynamic` string concatenation since Java 9).

## Generics and type erasure

Java generics are checked at compile time and **erased** at run time: `List<String>` and `List<Integer>` are both `List` in bytecode. Consequences:

- You cannot write `new T()`, `T.class`, `instanceof List<String>`, or overload methods that differ only in type arguments.
- To keep type information at run time, pass a `Class<T>` or use "super type tokens" (Jackson's `TypeReference<List<Order>>`).
- **Wildcards** follow **PECS** — Producer `extends`, Consumer `super`:

```java
static long sum(Collection<? extends Number> numbers) { ... }      // reads Numbers (producer)
static void fill(List<? super Integer> out) { out.add(42); }      // writes Integers (consumer)
```

- Arrays are covariant and checked at run time (`ArrayStoreException`); generics are invariant and checked at compile time (Book 25, Chapter 3).

## Interfaces, inheritance and composition

Interfaces can have `default`, `static` and `private` methods. Prefer interfaces and composition over deep class hierarchies; mark classes `final` unless designed for extension (Effective Java, Item 19). Sealed hierarchies make the set of subtypes explicit when inheritance is intended.

## Compact source files

Java 25 lets small programs skip the class boilerplate, which is useful for scripts and teaching:

```java
// Hello.java — run with: java Hello.java   (source-file mode compiles in memory)
void main() {
    IO.println("Hello from " + Runtime.version());
}
```

Multi-file source programs (Java 22) let `java Main.java` compile and run several source files without a build tool.

## What comes next

Chapter 2 goes beneath the language: how `.java` files become class files, how the JVM loads classes, and how objects and memory are laid out at run time.

!!! summary "Chapter summary"
    - Java ships every six months with an LTS every two years (17, 21, 25); run an LTS in production.
    - Records are immutable value carriers with generated equality; sealed types restrict subtypes; together they form algebraic data types.
    - Pattern matching (`instanceof`, `switch` with record deconstruction, guards) with exhaustiveness checking makes adding a variant a compile error everywhere it must be handled.
    - Text blocks, `var`, unmodifiable collection factories, sequenced collections and gatherers reduce boilerplate.
    - Streams are lazy; avoid boxing and misuse of `parallel()`; Optional is for return values; use JSpecify annotations for nullness.
    - Prefer unchecked exceptions and result types, try-with-resources, correct equals/hashCode, `BigDecimal` or integer minor units for money, and know the consequences of type erasure and PECS.

!!! exercise "Exercises"
    1. Model an order lifecycle (`Created`, `Paid`, `Shipped`, `Cancelled`, each with its own fields) as a sealed interface of records, and write an exhaustive `switch` that computes the allowed next actions.
    2. Add a new state and observe which switches fail to compile; compare with the same code using an enum plus nullable fields.
    3. Demonstrate the `Integer` cache bug with `==` and fix it.
    4. Write a JMH benchmark comparing a stream with `boxed()` against `mapToLong().sum()` and a plain loop for 1,000 and 1,000,000 elements.
    5. Add JSpecify annotations and NullAway to a small Gradle or Maven project and fix the nullness errors it reports.

!!! quiz "Quiz"
    1. What does a `record` generate, and what does it not give you automatically?
    2. Why is a sealed hierarchy with an exhaustive `switch` safer than `instanceof` chains with a default branch?
    3. What does `var` change and what does it not change about Java's typing?
    4. Why are LTS releases (17, 21, 25) the usual targets for production?
    5. Rewrite `if (o instanceof String) { String s = (String) o; ... }` with pattern matching.
