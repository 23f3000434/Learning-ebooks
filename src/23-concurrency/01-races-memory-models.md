# Race Conditions, Atomicity, Visibility and Memory Models

## Where we are

Book 22 covered concurrency between machines. This book covers concurrency inside one process: many threads or tasks sharing memory. Book 16, Chapter 5 showed the hardware side (cache coherence, memory ordering, atomics), and Book 17, Chapter 3 the OS side (scheduling, mutexes, deadlock). This book is the programmer's view across languages (Java, Go, Rust, C++, Python, JavaScript), starting with why unsynchronised code is wrong in ways that testing rarely shows.

How this book is built:

- Chapter 1: race conditions, atomicity, visibility and memory models.
- Chapter 2: locks, condition variables, semaphores and deadlocks.
- Chapter 3: atomics, memory ordering and lock-free programming.
- Chapter 4: event loops and async/await across languages.
- Chapter 5: thread pools, virtual threads, goroutines, channels and actors.
- Chapter 6: parallel programming (speedup laws, work stealing).
- Chapter 7: testing, debugging and profiling concurrent code.

Ideas this chapter uses:

- **Thread**: a stream of execution sharing its process's memory (Book 17, Chapter 2).
- **Store buffer and reordering**: CPUs and compilers may make writes visible to other cores in a different order (Book 16, Chapter 5).
- **Critical section**: code accessing shared state that must not run concurrently (Book 17, Chapter 3).

## The problem

A counter incremented by 8 threads, 1 million times each, ends at 5,213,447 instead of 8,000,000. A flag set by one thread is never seen by another, and a loop spins forever — but only in the optimized build. A singleton is initialized twice. These bugs are not rare edge cases: they follow directly from how compilers and CPUs execute code, and they appear in every language that shares memory between threads.

## First principle: without synchronization, threads may interleave in any order, and compilers and CPUs may reorder and cache memory operations — only synchronization establishes ordering and visibility between threads

**Concurrency** is structuring a program as independently executing tasks (which may or may not run at the same time). **Parallelism** is executing computations simultaneously on multiple cores. A single-core machine can run a concurrent program without parallelism; a GPU kernel is parallel without much concurrency structure.

## Race conditions

A **data race** is two threads accessing the same memory location concurrently, at least one writing, without synchronization. A **race condition** is the broader bug where correctness depends on timing.

```c
// counter.c — compile: cc -O2 -pthread counter.c
#include <pthread.h>
#include <stdio.h>

long counter = 0;

void *work(void *arg) {
    for (int i = 0; i < 1000000; i++) counter++;      // read, add, write: three steps
    return NULL;
}

int main(void) {
    pthread_t t[8];
    for (int i = 0; i < 8; i++) pthread_create(&t[i], NULL, work, NULL);
    for (int i = 0; i < 8; i++) pthread_join(t[i], NULL);
    printf("%ld\n", counter);                          // expected 8000000
}
```

At `-O0` the result is typically far below 8,000,000 (lost updates: two threads read the same value, both add 1, both write back). At `-O2` the compiler may turn each thread's loop into a single `counter += 1000000`, so results look closer to correct or vary in different ways — and because a data race is **undefined behaviour** in C and C++, the compiler is allowed to do anything. The bug is the race, not the number.

`counter++` is a **read-modify-write**:

```text
thread A: load counter (41)        thread B: load counter (41)
thread A: add 1 → 42               thread B: add 1 → 42
thread A: store 42                 thread B: store 42        → one increment lost
```

The same bug in higher-level languages:

```java
class Stats { int hits = 0; void hit() { hits++; } }     // not atomic in Java either
```

```python
# CPython's GIL does not make `+=` atomic: it compiles to several bytecodes,
# and the interpreter can switch threads between them (and free-threaded Python 3.13+ has no GIL at all).
counter += 1
```

```go
// go run -race main.go  → WARNING: DATA RACE
var counter int
for i := 0; i < 8; i++ { go func() { for j := 0; j < 1e6; j++ { counter++ } }() }
```

### Check-then-act races

```java
if (!map.containsKey(key)) {           // thread A and B both see "absent"
    map.put(key, expensiveCompute());   // both compute and put; one result overwrites the other
}
// Fix: map.computeIfAbsent(key, k -> expensiveCompute()) on a ConcurrentHashMap (atomic per key)
```

The same pattern appears with files (`if not exists: create` → use `O_CREAT | O_EXCL`), databases (Book 21, Chapter 5: unique constraints), and lazy initialization.

!!! challenge "Checkpoint: lose updates on purpose"
    Write a program where 8 threads each increment a shared counter 1 million times without synchronisation, run it 5 times, then fix it with a lock and with an atomic. You are ready to continue if the unsynchronised totals are below 8 million and vary between runs, both fixes give exactly 8 million, and you can explain the lost update at the instruction level.

## Visibility: why a thread may never see a write

```java
class Worker {
    boolean running = true;                       // not volatile
    void run() { while (running) { /* work without synchronization */ } }
    void stop() { running = false; }              // called from another thread
}
```

The JIT compiler may hoist the read of `running` out of the loop (it sees no writes inside the loop and no synchronization), turning it into `if (running) while (true) {...}` — the loop never ends. Declaring `volatile boolean running` forces each read to observe the latest write and forbids that optimization. In C/C++, the equivalent is `std::atomic<bool>` (not `volatile`, which in C/C++ is for memory-mapped I/O and gives no inter-thread guarantees).

Hardware adds its own effects: each core has a **store buffer**; a store may sit there before becoming visible to other cores, and loads may be satisfied before earlier stores drain. Caches are kept coherent (MESI protocol — Book 16, Chapter 5), but **ordering** between different addresses is not guaranteed without fences.

## Reordering

Both compilers and CPUs reorder memory operations when the reordering is invisible **to a single thread**. Another thread may observe it:

```text
initially x = 0, y = 0
thread 1:  x = 1; r1 = y;
thread 2:  y = 1; r2 = x;
```

Intuitively at least one of r1, r2 must be 1. On x86, **r1 = 0 and r2 = 0** is possible: each store waits in its core's store buffer while the subsequent load reads the old value from cache (store→load reordering, the one reordering x86-TSO allows). ARM and POWER allow even more reorderings (load→load, store→store, load→store). Code that "works on x86" can break on ARM servers (AWS Graviton, Apple Silicon) — a real issue when migrating fleets.

| Architecture | Memory model | Allowed reorderings (without fences) |
|---|---|---|
| x86-64 | TSO (total store order) | Store → later load |
| ARMv8 / AArch64 | Weak (with multi-copy atomicity) | Most reorderings |
| POWER | Weak, not multi-copy atomic | Most reorderings, writes visible to different cores at different times |
| RISC-V | RVWMO (weak), optional TSO extension | Most reorderings |

## Language memory models and happens-before

Languages define **memory models** that specify which writes a read may observe, abstracting over hardware. The central concept is **happens-before**:

- Within one thread, program order is happens-before.
- A **release** operation (unlocking a mutex, writing a volatile/atomic with release semantics, closing a Go channel, completing a future) happens-before a matching **acquire** that observes it (locking the same mutex, reading the volatile/atomic, receiving from the channel).
- Happens-before is transitive.

If a write happens-before a read, the read sees that write (or a later one). If two conflicting accesses are not ordered by happens-before, there is a **data race**:

| Language | Data race consequence |
|---|---|
| C, C++ | **Undefined behaviour** — anything may happen |
| Java | Defined but weak: reads may see unexpected values; no "out of thin air" values; type safety preserved |
| Go | The memory model says racy programs may observe torn or unexpected values; the race detector reports them; the program may crash with corrupted maps ("concurrent map writes" fatal error) |
| Rust | Data races are **impossible in safe Rust**: the type system (ownership, `Send`/`Sync`) rejects them at compile time |
| JavaScript | Single-threaded per realm; shared memory only via `SharedArrayBuffer` + `Atomics` |
| Python | GIL builds serialize bytecodes but not compound operations; free-threaded builds (3.13+, officially supported from 3.14) use per-object locking inside the interpreter, but user code still needs synchronization |

**Data-race-free programs behave sequentially consistently** (the "DRF-SC" guarantee of Java, C++ (with default atomics), Go): if you synchronize all shared accesses correctly, you can reason as if operations interleave in some single order. That is the practical rule: **synchronize every access to shared mutable data**, and you do not need to reason about reordering.

## Ways to make sharing safe

| Approach | Idea | Examples |
|---|---|---|
| **Don't share** | Each thread owns its data; communicate by messages | Go channels, actors, worker processes, thread-local storage |
| **Immutability** | Shared data never changes after construction | Java records/`final` fields, persistent collections, Rust `Arc<T>` without interior mutability |
| **Locks** | One thread at a time in a critical section | Mutexes, `synchronized`, `RwLock` (Chapter 2) |
| **Atomics** | Indivisible operations on single variables | `AtomicLong`, `std::atomic`, `sync/atomic` (Chapter 3) |
| **Confinement** | Only one thread touches it by design | UI thread in Android/iOS/browsers; event loops (Chapter 4) |
| **Transactions** | Optimistic concurrency, retry on conflict | Databases, software transactional memory (Clojure, Haskell STM) |

## Safe publication and double-checked locking

Publishing an object to other threads requires that its construction **happens-before** other threads see the reference. The classic broken pattern:

```java
class Config {
    private static Config instance;                  // BROKEN without volatile
    static Config get() {
        if (instance == null) {                      // unsynchronized read
            synchronized (Config.class) {
                if (instance == null) instance = new Config();   // reference may be published
            }                                                     // before fields are initialized
        }
        return instance;                             // another thread may see a partially constructed object
    }
}
```

Fixes: declare `instance` as `volatile`, or use the initialization-on-demand holder idiom (class initialization is thread-safe in Java), or simply initialize eagerly. In C++, function-local `static` initialization is thread-safe since C++11; in Go, `sync.Once`; in Rust, `std::sync::OnceLock` / `LazyLock`.

## Thread safety of library types

Know which standard types are safe to share:

| Not thread-safe (external sync needed) | Thread-safe alternatives |
|---|---|
| Java `HashMap`, `ArrayList`, `SimpleDateFormat` | `ConcurrentHashMap`, `CopyOnWriteArrayList`, `DateTimeFormatter` (immutable) |
| Go built-in `map` (concurrent writes crash the program) | `sync.Map` (for specific patterns) or a map + `sync.Mutex` |
| Python `dict`/`list` compound operations | `queue.Queue`, locks |
| C++ STL containers | External mutexes; concurrent containers from TBB/folly/Abseil |
| JavaScript — single-threaded | Workers share nothing except `SharedArrayBuffer` |

`HashMap` concurrent modification in old Java versions could even create cycles in bucket lists during resizing, causing threads to spin at 100% CPU forever — a famous production failure mode.

## What comes next

Locks are the basic tool for making shared state safe. Chapter 2 covers mutexes, read-write locks, condition variables, semaphores and how to avoid deadlocks.

!!! summary "Chapter summary"
    - Concurrency structures independent tasks; parallelism runs them simultaneously.
    - Data races (unsynchronized conflicting accesses) and check-then-act races cause lost updates and duplicated work in every language; `x++` is not atomic.
    - Compilers and CPUs reorder and buffer memory operations; x86 allows store→load reordering, ARM and POWER much more — code can break when moving to ARM.
    - Language memory models define happens-before via release/acquire operations (locks, volatile/atomics, channels); data-race-free programs behave sequentially consistently.
    - C/C++ data races are undefined behaviour; Rust prevents them at compile time; Java, Go and Python need explicit synchronization.
    - Make sharing safe by not sharing, immutability, locks, atomics, confinement or transactions; publish objects safely; know which library types are thread-safe.

!!! exercise "Exercises"
    1. Run the C counter at `-O0` and `-O2` and with `-fsanitize=thread`; read the ThreadSanitizer report.
    2. Reproduce the non-terminating `running` loop in Java (run long enough for JIT compilation), then fix it with `volatile` and explain why.
    3. Write the store-buffer litmus test (x/y, r1/r2) in C++ with relaxed atomics and run it millions of times on x86 and on an ARM machine (e.g., Graviton or Apple Silicon); count outcomes.
    4. Use `go run -race` on a program that updates a map from two goroutines; then fix it with a mutex.
    5. Convert the broken double-checked locking example into three correct versions (volatile, holder idiom, eager) and explain the happens-before edge in each.

!!! quiz "Quiz"
    1. A flag `running` is set to false by one thread while another loops `while (running) {}`. Why might the loop never stop in Java or C++, and what fixes it?
    2. What is a data race, and why is it undefined behaviour in C++ but not in Java?
    3. Explain "check-then-act" with an example from a web application.
    4. What does a happens-before relationship guarantee?
    5. Why does Python's GIL not make `counter += 1` safe across threads?
