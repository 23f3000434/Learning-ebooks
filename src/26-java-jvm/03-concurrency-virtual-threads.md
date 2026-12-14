# Java Concurrency: The Memory Model, java.util.concurrent and Virtual Threads

## Where we are

Chapter 2 covered the JVM's memory layout. This chapter covers concurrency on it: the Java Memory Model (happens-before, `volatile`, `final`), locks (`synchronized` and `ReentrantLock`), atomics and `LongAdder`, concurrent collections, executors and `CompletableFuture`, and virtual threads with structured concurrency. It applies Book 23 to Java specifically.

Ideas this chapter uses:

- **Happens-before**: the ordering rule that guarantees visibility between threads (Book 23, Chapter 1).
- **Contention and false sharing**: costs of shared memory (Book 16, Chapter 5).
- **Virtual threads**: cheap threads scheduled by the JVM onto carrier threads (Book 23, Chapter 5).

## The problem

A Java service handles 2,000 requests per second, each making three downstream HTTP calls of 50 ms. With 200 platform threads, it tops out at about 1,300 requests per second; adding threads costs memory and context switches. Elsewhere in the same codebase, a cache sometimes returns stale data on one CPU core, and a `HashMap` shared between threads occasionally loses entries. Java gives you a precise memory model, a large concurrency library, and since Java 21 virtual threads. Using them correctly requires knowing exactly what each guarantees.

## First principle: in Java, a write by one thread is guaranteed visible to another only if a happens-before relationship connects them; locks, volatile variables, thread start/join and the concurrent collections create those relationships, and nothing else does

## The Java Memory Model

The **Java Memory Model** (JMM, JSR-133, Java 5) defines which values a read may see. Without synchronization, compilers and CPUs may reorder and cache operations, so one thread can see another's writes late, never, or out of order (Book 23, Chapter 1).

**Happens-before** rules (the ones you use daily):

| Rule | Guarantee |
|---|---|
| Program order | Within one thread, each action happens-before the next |
| Monitor lock | Unlocking a monitor happens-before every later lock of the same monitor |
| Volatile | A write to a volatile field happens-before every later read of that field |
| Thread start | `t.start()` happens-before every action in `t` |
| Thread join | Every action in `t` happens-before `t.join()` returns |
| Final fields | After a constructor finishes, other threads see correctly initialized `final` fields, if `this` did not escape during construction |
| Concurrent library | Putting into a `ConcurrentHashMap`, `BlockingQueue`, completing a `Future`, `CountDownLatch.countDown` → actions before happen-before the corresponding get/take/await |

Happens-before is **transitive**: if A hb B and B hb C, then A hb C. That is how a volatile flag "publishes" ordinary writes made before it:

```java
class Config {
    private Map<String, String> values;           // plain field
    private volatile boolean ready;               // the publication point

    void load() {                                 // thread 1
        values = readFromDisk();
        ready = true;                             // volatile write
    }
    String get(String k) {                        // thread 2
        if (!ready) return null;                  // volatile read
        return values.get(k);                     // guaranteed to see the loaded map
    }
}
```

A **data race** is two accesses to the same variable from different threads, at least one a write, not ordered by happens-before. Racy programs can observe surprising values; the JMM guarantees only that you never see "out-of-thin-air" values or torn reads of references and 32-bit values. `long` and `double` writes may tear on 32-bit JVMs unless volatile.

### Broken patterns and fixes

```java
// BROKEN: the loop may never see the update (the JIT can hoist the read out of the loop)
private boolean running = true;
void worker() { while (running) { doWork(); } }
void stop()   { running = false; }
// FIX: private volatile boolean running = true;
```

```java
// BROKEN double-checked locking (without volatile, another thread can see a non-null but
// not fully constructed instance)
private static Service instance;
static Service get() {
    if (instance == null) {
        synchronized (Service.class) {
            if (instance == null) instance = new Service();
        }
    }
    return instance;
}
// FIX: declare instance volatile — or better, use the holder idiom (Chapter 2) or an enum singleton
```

```java
// BROKEN: count++ is read-modify-write; volatile does not make it atomic
private volatile int count;
void hit() { count++; }                       // lost updates under contention
// FIX: AtomicInteger.incrementAndGet(), LongAdder.increment() for hot counters, or a lock
```

## Locks

### `synchronized`

Every object has an intrinsic **monitor**. `synchronized` methods and blocks acquire it, giving mutual exclusion and happens-before between unlock and the next lock. It is reentrant: a thread holding the lock can enter again.

```java
private final Object lock = new Object();          // private lock object: outside code cannot lock it
private final Map<String, Integer> stock = new HashMap<>();

boolean reserve(String sku, int qty) {
    synchronized (lock) {
        int available = stock.getOrDefault(sku, 0);
        if (available < qty) return false;
        stock.put(sku, available - qty);           // check-then-act is atomic inside the lock
        return true;
    }
}
```

Waiting for a condition uses `wait`/`notifyAll` inside `synchronized`, always in a loop (spurious wakeups, Book 23, Chapter 2). Prefer the higher-level tools below.

### `java.util.concurrent.locks`

| Tool | Use |
|---|---|
| `ReentrantLock` | `tryLock` with timeout, interruptible locking, fair mode, multiple `Condition`s |
| `ReentrantReadWriteLock` | Many readers or one writer; helps only when reads are long and frequent |
| `StampedLock` | Optimistic reads (read without locking, then validate the stamp) for read-mostly data |

```java
private final ReentrantLock lock = new ReentrantLock();
boolean transfer(Account from, Account to, long cents) throws InterruptedException {
    if (!lock.tryLock(100, TimeUnit.MILLISECONDS)) return false;    // bounded waiting instead of deadlock
    try {
        from.debit(cents);
        to.credit(cents);
        return true;
    } finally {
        lock.unlock();                               // always in finally
    }
}
```

Deadlock rules from Book 23 apply: acquire multiple locks in a consistent global order (for example by account ID), hold locks briefly, never call unknown code (callbacks, remote calls) while holding a lock. Detect deadlocks in a running JVM with `jstack <pid>` or `jcmd <pid> Thread.print`, which prints "Found one Java-level deadlock" with the threads and locks involved.

## Atomics and adders

```java
AtomicLong sequence = new AtomicLong();
long next = sequence.incrementAndGet();                         // lock-free CAS loop

AtomicReference<Config> current = new AtomicReference<>(initial);
current.updateAndGet(c -> c.withTimeout(Duration.ofSeconds(5)));  // function may run more than once: keep it pure

LongAdder requests = new LongAdder();                           // striped counter: per-cell sums, combined on read
requests.increment();
long total = requests.sum();
```

`LongAdder` scales far better than `AtomicLong` under heavy write contention because threads update different cells (avoiding the cache-line ping-pong described in Book 16, Chapter 5). `VarHandle` gives fine-grained access modes (acquire/release, opaque, plain) for library authors.

!!! challenge "Checkpoint: contention measured"
    Benchmark 8 threads incrementing an `AtomicLong` versus a `LongAdder` 10 million times each. You are ready to continue if `LongAdder` is several times faster and you can explain why using cache-line contention, and when `AtomicLong` is still the right choice.

## Concurrent collections

| Collection | Properties |
|---|---|
| `ConcurrentHashMap` | Lock-free reads, fine-grained locking per bin on writes; atomic `compute`, `computeIfAbsent`, `merge`; weakly consistent iteration (never throws `ConcurrentModificationException`) |
| `CopyOnWriteArrayList` | Every write copies the array; iteration on a snapshot; for small, read-mostly lists such as listeners |
| `ConcurrentLinkedQueue` / `Deque` | Lock-free unbounded queues |
| `ArrayBlockingQueue`, `LinkedBlockingQueue` | Bounded blocking queues for producer-consumer with backpressure |
| `SynchronousQueue` | Hand-off with zero capacity |
| `PriorityBlockingQueue`, `DelayQueue` | Ordered and delayed work |
| `ConcurrentSkipListMap` | Sorted concurrent map |

The most common `ConcurrentHashMap` bug is a non-atomic check-then-act made from atomic parts:

```java
// BROKEN: two threads can both see null and both put
if (!counts.containsKey(word)) counts.put(word, 0);
counts.put(word, counts.get(word) + 1);

// CORRECT: one atomic operation
counts.merge(word, 1, Integer::sum);

// caches: computeIfAbsent runs the loader at most once per key at a time
Order order = cache.computeIfAbsent(id, this::loadOrder);   // keep the loader short; it runs while holding the bin lock
```

A plain `HashMap` shared between threads without synchronization can lose entries and corrupt its internal structure (before Java 8, concurrent resizes could even create cycles that hung `get` forever).

## Executors and thread pools

```java
ExecutorService pool = new ThreadPoolExecutor(
        16, 16,                                          // core and max threads
        0, TimeUnit.SECONDS,
        new ArrayBlockingQueue<>(1_000),                 // BOUNDED queue
        Thread.ofPlatform().name("pricing-", 0).factory(),   // named threads show up in thread dumps
        new ThreadPoolExecutor.CallerRunsPolicy());      // when full, the submitting thread runs the task: backpressure
```

Rules learned from incidents:

- **Bound the queue.** `Executors.newFixedThreadPool` uses an unbounded `LinkedBlockingQueue`. Under overload, tasks pile up until the heap is exhausted, and latency grows without limit before that.
- **Name threads**, so that thread dumps and profiles are readable.
- **Size by workload.** CPU-bound pools should have about as many threads as cores. I/O-bound pools need more threads (Little's law: threads ≈ throughput × time blocked per task), or virtual threads.
- **Separate pools for separate dependencies** (bulkheads, Book 06). Then a slow downstream exhausts only its own pool.
- **Shut down**: `pool.shutdown(); pool.awaitTermination(30, SECONDS)` on application stop. Since Java 19, `ExecutorService` is `AutoCloseable`.
- **Handle `InterruptedException` properly**: either rethrow it, or restore the flag with `Thread.currentThread().interrupt()` and return. Swallowing it breaks cancellation and shutdown.

### CompletableFuture

```java
CompletableFuture<Price>     price  = CompletableFuture.supplyAsync(() -> pricing.quote(sku), ioPool);
CompletableFuture<Inventory> stock  = CompletableFuture.supplyAsync(() -> inventory.check(sku), ioPool);

CompletableFuture<Offer> offer = price
        .thenCombine(stock, Offer::new)
        .orTimeout(300, TimeUnit.MILLISECONDS)
        .exceptionally(e -> Offer.unavailable(sku));
```

Pitfalls:

- Without an explicit executor, async stages run on the common ForkJoinPool. That pool has as many threads as cores minus one, so blocking I/O in it starves everything else that uses it, including parallel streams.
- If an exception is never observed it is lost silently, so always end chains with `exceptionally`/`handle` or join them.
- Cancelling a `CompletableFuture` does not interrupt the work already running.
- Deeply chained callbacks lose the stack-trace context.

Virtual threads make much of this unnecessary for I/O-bound code.

## Virtual threads

A **platform thread** is a thin wrapper around an OS thread. It costs about 1 MB of reserved stack and kernel scheduling, and a JVM can run thousands of them, not millions. A **virtual thread** (Java 21, JEP 444) is a thread implemented by the JVM. Its stack is stored on the heap as a resizable chunk, and it runs by being **mounted** on a small pool of carrier platform threads (a ForkJoinPool with one carrier per core by default). When a virtual thread blocks on I/O, a lock, `sleep` or a queue, the JVM **unmounts** it, copying its frames to the heap, and the carrier runs another virtual thread. When the I/O completes, the virtual thread is scheduled again.

The result is the scalability of async I/O with the simple blocking programming model. Code reads top to bottom, exceptions and stack traces work, and debuggers and profilers understand it.

```java
try (ExecutorService executor = Executors.newVirtualThreadPerTaskExecutor()) {
    List<Future<Quote>> futures = suppliers.stream()
            .map(s -> executor.submit(() -> s.quote(request)))     // one virtual thread per task: no pooling
            .toList();
    for (var f : futures) results.add(f.get());
}                                                                  // close() waits for all tasks

Thread.ofVirtual().name("import-", 0).start(() -> importFile(path));
```

Spring Boot 3.2+ runs request handling on virtual threads when you set `spring.threads.virtual.enabled=true`. Tomcat and Jetty create one virtual thread per request.

Working through the arithmetic from the problem statement:

- With 200 platform threads and about 150 ms of blocking per request, throughput is at most 200 / 0.15 ≈ 1,333 requests per second.
- With virtual threads, the limit becomes downstream capacity, connection pools and CPU, not thread count. 2,000 requests per second × 0.15 s means about 300 virtual threads alive at any moment, which is trivial.

### What virtual threads do not do, and their pitfalls

- **They do not make CPU-bound work faster.** Use parallel streams, ForkJoin or a fixed pool sized to cores.
- **Do not pool them.** Create one per task. Pooling defeats the design.
- **Limit concurrency to scarce resources explicitly.** Thread-pool size used to cap concurrency by accident. With virtual threads, 10,000 concurrent requests can hit a database pool of 20 connections, or a rate-limited API, all at once. Use a `Semaphore` or the connection pool's own limit, and set timeouts.

```java
private final Semaphore paymentApiPermits = new Semaphore(50);
Quote callPaymentApi(Request r) throws InterruptedException {
    if (!paymentApiPermits.tryAcquire(200, TimeUnit.MILLISECONDS)) throw new OverloadedException();
    try { return client.call(r); } finally { paymentApiPermits.release(); }
}
```

- **Pinning.** A virtual thread is pinned to its carrier, which then cannot run anything else, while it executes native code (JNI, some file-system operations). Before Java 24, holding a `synchronized` monitor while blocking also pinned it. JEP 491 (Java 24) removed that limitation. On Java 21, replace `synchronized` around blocking calls with `ReentrantLock`, and detect pinning with JFR's `jdk.VirtualThreadPinned` event.
- **ThreadLocals.** Each virtual thread has its own, and with millions of threads, expensive per-thread caches (such as formatters stored in ThreadLocals) multiply. Prefer **scoped values** (final in Java 25) for passing immutable context such as request IDs or the authenticated user:

```java
static final ScopedValue<User> CURRENT_USER = ScopedValue.newInstance();

ScopedValue.where(CURRENT_USER, user).run(() -> handle(request));   // bound for this call tree only
User u = CURRENT_USER.get();                                         // anywhere below, including child tasks
```

- **Thread dumps** with thousands of virtual threads: use `jcmd <pid> Thread.dump_to_file -format=json dump.json`.

### Structured concurrency

**Structured concurrency** (a preview API through Java 25) treats a group of concurrent subtasks as one unit:

- subtasks cannot outlive the scope that started them;
- if one fails, the others are cancelled;
- cancelling the parent cancels the children.

```java
// API shape as of the Java 25 preview (StructuredTaskScope.open with Joiners); requires --enable-preview
Offer offer(String sku) throws InterruptedException {
    try (var scope = StructuredTaskScope.open()) {                // default policy: fail fast if any subtask fails
        Subtask<Price> price     = scope.fork(() -> pricing.quote(sku));
        Subtask<Inventory> stock = scope.fork(() -> inventory.check(sku));
        scope.join();                                              // waits; throws if a subtask failed
        return new Offer(price.get(), stock.get());
    }                                                              // no leaked threads, ever
}
```

## Choosing a concurrency approach in Java

| Workload | Approach |
|---|---|
| Request/response services with I/O | Virtual threads with blocking code; semaphores and pools for downstream limits |
| CPU-bound parallel computation | ForkJoinPool, parallel streams on large arrays, fixed pools with one thread per core |
| Streaming with backpressure, many sources | Reactive (Project Reactor, RxJava), Kafka Streams, or virtual threads with bounded queues |
| Shared counters and caches | `LongAdder`, `ConcurrentHashMap.merge` and `computeIfAbsent`, Caffeine for caches |
| Coordination | `CountDownLatch`, `Semaphore`, `CyclicBarrier`, `Phaser`, `BlockingQueue` |

Reactive frameworks (WebFlux, Reactor) were largely a workaround for the cost of threads. With virtual threads, new services can usually use simple blocking code. Reactive streams remain useful for real streaming pipelines and backpressure across asynchronous boundaries.

## What comes next

Chapter 4 covers how HotSpot makes Java fast and keeps memory under control: the JIT, garbage collectors and diagnosing memory problems.

!!! summary "Chapter summary"
    - The JMM defines visibility through happens-before: program order, monitor unlock→lock, volatile write→read, start, join, final fields and concurrent-library hand-offs; data races give unpredictable results.
    - Fix stop flags with volatile, lazy singletons with the holder idiom, and read-modify-write with atomics, LongAdder or locks.
    - Use private lock objects, ReentrantLock for timeouts, consistent lock ordering, and jstack to find deadlocks.
    - ConcurrentHashMap's atomic `merge`/`compute`/`computeIfAbsent` replace check-then-act; shared HashMaps corrupt.
    - Thread pools need bounded queues, names, workload-based sizes, bulkheads and correct interrupt handling; CompletableFuture needs explicit executors and error handling.
    - Virtual threads give blocking code async-level scalability; do not pool them, limit access to scarce resources with semaphores, watch pinning (fixed for synchronized in Java 24), prefer scoped values, and use structured concurrency for subtask groups.

!!! exercise "Exercises"
    1. Write a test that demonstrates lost updates with `count++` from 8 threads, then fix it three ways and benchmark them with JMH.
    2. Create a deliberate deadlock between two locks, capture it with `jcmd Thread.print`, and fix it with lock ordering.
    3. Build a service endpoint that calls three slow downstream mocks; measure throughput with a 200-thread platform pool and with virtual threads.
    4. Add a database connection pool of 10 to the virtual-thread version and observe what happens at 1,000 concurrent requests with and without a semaphore and timeouts.
    5. On Java 21, record a JFR with `jdk.VirtualThreadPinned` while virtual threads block inside `synchronized`; fix it with `ReentrantLock`, then rerun on Java 25 without the fix.

!!! quiz "Quiz"
    1. Why is `HashMap` unsafe to share between threads even if only one thread writes?
    2. What does `ConcurrentHashMap.computeIfAbsent` guarantee, and what must the mapping function avoid?
    3. Why should a `CompletableFuture` chain doing blocking I/O use a dedicated executor instead of the common pool?
    4. When do virtual threads not help throughput?
    5. Why must `final` fields be set in the constructor for safe publication?
