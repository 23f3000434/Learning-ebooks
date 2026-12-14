# Multicore: Cache Coherence, Memory Ordering, Atomics and NUMA

## Where we are

Chapter 4 covered caches for one core. Every modern machine has many cores, each with private caches. This chapter covers how hardware keeps those caches consistent (MESI), the hidden costs of sharing (false and true sharing), memory ordering (what other cores see and when), atomic instructions, how locks are built on them, NUMA, and the scaling limits described by Amdahl's law. Book 17, Chapter 3 builds synchronisation on top of this.

Ideas this chapter uses:

- **Cache line**: the 64-byte unit in which caches store and move data (Chapter 4).
- **Race condition**: a result that depends on the timing of concurrent operations (Book 00, Chapter 3; Book 05, Chapter 1).
- **Atomic operation**: an operation that other cores see as all-or-nothing.

## The problem

You add threads to make a program faster and it gets slower. Two counters updated by two different threads — no shared variable at all — run 10× slower than one thread doing both. A lock-free queue that works perfectly on your x86 laptop corrupts data on an ARM server. A database on a two-socket machine gets 30% slower when it is moved to a bigger instance.

These are hardware effects. Every concurrency library, from Java's `java.util.concurrent` to Go channels to Rust's `Arc<Mutex<T>>`, is built on the mechanisms in this chapter. Book 23 covers concurrent programming; this chapter explains what the hardware actually guarantees.

## First principle: every core has its own caches, so the hardware must keep copies consistent — and that consistency is not free or instant

Each core has private L1 and L2 caches. If core 0 and core 1 both cache the line containing variable `x`, and core 0 writes `x`, core 1 must not keep reading the old value forever. **Cache coherence** protocols solve this. But coherence works on whole **64-byte lines**, takes time (tens to hundreds of cycles to move a line between cores), and says nothing about the **order** in which different variables become visible. Those three facts explain nearly every multicore performance and correctness surprise.

## Cache coherence: MESI

Most CPUs use a variant of the **MESI** protocol. Each cache line in each core's cache is in one of four states:

| State | Meaning | Can read? | Can write? |
|---|---|---|---|
| **M**odified | Only this core has it; it is dirty (differs from memory) | Yes | Yes |
| **E**xclusive | Only this core has it; clean | Yes | Yes (silently becomes M) |
| **S**hared | Several cores may have it; clean | Yes | No — must first invalidate others |
| **I**nvalid | Not usable | No | No |

A write to a line in state S sends an **invalidate** message to every other core holding it; they move to I. Their next read misses and must fetch the line from the writer's cache. Intel uses MESIF (adds Forward), AMD MOESI (adds Owned) — refinements that reduce memory traffic.

Coherence traffic between cores on one chip costs roughly **40–100 ns** per transfer; across sockets, **100–200+ ns**. A line that is written alternately by two cores "ping-pongs" between them, and every write pays that cost.

## False sharing

```c
#include <pthread.h>
#include <stdio.h>

struct Counters { long a; long b; };          /* a and b share one 64-byte line */
struct Counters c;

void *inc_a(void *_) { for (long i = 0; i < 500000000; i++) c.a++; return NULL; }
void *inc_b(void *_) { for (long i = 0; i < 500000000; i++) c.b++; return NULL; }

int main(void) {
    pthread_t t1, t2;
    pthread_create(&t1, NULL, inc_a, NULL);
    pthread_create(&t2, NULL, inc_b, NULL);
    pthread_join(t1, NULL); pthread_join(t2, NULL);
    printf("%ld %ld\n", c.a, c.b);
}
```

Compile with `-O1` and `volatile` counters (or look at the assembly to be sure the loop really stores each time). The threads touch different variables, yet each write invalidates the other core's copy of the line. Typical result:

```text
same cache line:        3.2 s
padded (separate lines): 0.35 s
```

The fix is to put independently written data on separate lines:

```c
struct Counters {
    _Alignas(64) long a;
    _Alignas(64) long b;
};
```

Real-world examples:

- Java's `LongAdder` keeps an array of padded cells (annotated `@Contended`) so threads increment different lines, then sums them on read. Under contention it is far faster than `AtomicLong`.
- The LMAX Disruptor (a high-performance Java queue) pads its sequence counters to 128 bytes, because Intel's spatial prefetcher pulls pairs of lines.
- Per-thread or per-core counters in the Linux kernel (`percpu` variables) and in metrics libraries avoid shared writes entirely.
- Go's `sync.Pool` and Java's `ThreadLocalRandom` exist to avoid shared mutable state.

Detect false sharing with `perf c2c` on Linux, which reports cache lines with heavy cross-core traffic ("HITM" — hit in a modified line in another cache).

## True sharing: contention

Even without false sharing, a single variable written by many cores (a global counter, a lock word, the head of a queue) becomes a bottleneck: only one core can own the line in M state at a time. Throughput of a contended atomic increment across 32 cores is often **lower** than on one core.

Design rule: **scale by not sharing.** Shard counters, partition work, give each thread its own buffer, and combine results at the end — the same principle as sharding a database (Book 06), applied inside one machine.

!!! challenge "Checkpoint: demonstrate false sharing"
    Write a program where 4 threads each increment their own counter 100 million times, with the counters adjacent in one array, then padded to 64 bytes apart. You are ready to continue if the padded version is several times faster and you can explain why using cache-line ownership.

## Memory ordering: what other cores see, and when

Coherence guarantees that all cores eventually agree on the value of **each single location**. It does **not** guarantee that writes to **different** locations become visible in program order.

Why reordering happens:

- **Store buffers**: a core puts writes in a private store buffer and continues; the write reaches the cache (and becomes visible to others) later. The core reads its own buffered writes, so it sees its own program order; other cores do not.
- Out-of-order execution may perform loads early.
- **Compilers** also reorder, cache values in registers, and remove "redundant" loads.

### The classic example

```text
Initially x = 0, y = 0
Thread 1:            Thread 2:
  x = 1                y = 1
  r1 = y               r2 = x
```

Can both `r1` and `r2` be 0? Under "sequential consistency" (the intuitive model, where all operations interleave in one global order), no. On real x86 hardware, **yes** — each thread's write sits in its store buffer while its read goes ahead. Test programs that run this millions of times observe `r1 == r2 == 0` regularly.

### Hardware memory models

| Architecture | Model | What may be reordered |
|---|---|---|
| x86-64 | **TSO** (Total Store Order) | Only a later load ahead of an earlier store to a different address |
| ARM64, RISC-V (RVWMO), POWER | **Weak / relaxed** | Almost any pair of independent loads and stores |

Code that "works" on x86 because of TSO can break on ARM. A common example is a hand-written publish flag:

```c
/* Thread 1 (producer) */          /* Thread 2 (consumer) */
data = 42;                          while (!ready) ;      /* spin */
ready = 1;                          printf("%d\n", data); /* may print 0 on ARM! */
```

On ARM, the store to `ready` may become visible before the store to `data`, or the consumer's load of `data` may be performed before its load of `ready`. The compiler may also hoist `ready` out of the loop and spin forever. Plain variables are not enough on any architecture.

### Fences and acquire/release

Hardware offers **fences** (barriers) that forbid reordering across them: x86 `mfence` (and any `lock`-prefixed instruction), ARM `dmb ish`, plus ARM's one-way `ldar` (load-acquire) and `stlr` (store-release).

Languages expose this through **memory models** and **atomics**:

| Ordering | Guarantee | Typical use |
|---|---|---|
| **Relaxed** | Atomicity only; no ordering with other variables | Statistics counters |
| **Release** (on a store) | All earlier reads/writes of this thread become visible before this store | Publishing data: write data, then release-store the flag |
| **Acquire** (on a load) | All later reads/writes of this thread happen after this load | Consuming data: acquire-load the flag, then read data |
| **Sequentially consistent** | A single global order of all seq_cst operations | The default; simplest to reason about |

The correct publish pattern in C11/C++:

```c
#include <stdatomic.h>
int data;
atomic_int ready = 0;

/* producer */
data = 42;
atomic_store_explicit(&ready, 1, memory_order_release);

/* consumer */
while (!atomic_load_explicit(&ready, memory_order_acquire)) ;
printf("%d\n", data);            /* guaranteed to print 42 */
```

The same idea in other languages:

| Language | Tool |
|---|---|
| Java | `volatile` fields (sequentially consistent loads/stores), `final` field semantics, `VarHandle` with `setRelease`/`getAcquire`, `AtomicInteger` |
| C# | `volatile`, `Volatile.Read/Write`, `Interlocked` |
| Go | `sync/atomic` (sequentially consistent), channels, mutexes — the Go memory model defines "happens before" |
| Rust | `std::sync::atomic` with `Ordering::{Relaxed, Acquire, Release, AcqRel, SeqCst}` |
| JavaScript | `Atomics` on `SharedArrayBuffer` (sequentially consistent) |

The rule all of these share: **a data race** (two threads access the same variable, at least one writes, and no synchronization orders them) is a bug. In C/C++ it is undefined behavior; in Java it gives surprising but bounded results. Use locks, atomics or channels — never plain variables — to communicate between threads.

## Atomic read-modify-write instructions

To increment a shared counter correctly, the read, add and write must be one indivisible operation:

| Operation | x86-64 | ARM64 (v8.1+ LSE) | Older ARM |
|---|---|---|---|
| Fetch-and-add | `lock xadd` | `ldadd` | `ldxr`/`stxr` retry loop |
| Compare-and-swap (CAS) | `lock cmpxchg` | `cas` | `ldxr`/`stxr` loop |
| Exchange | `xchg` (implicitly locked) | `swp` | loop |

The `lock` prefix makes the core hold the cache line in M state for the duration of the operation. An uncontended atomic increment costs ~5–20 cycles; a contended one costs a cache-line transfer (40–100+ ns) per operation.

**Compare-and-swap** is the foundation of lock-free algorithms:

```java
// AtomicLong.incrementAndGet, conceptually
long current, next;
do {
    current = value.get();
    next = current + 1;
} while (!value.compareAndSet(current, next));   // retry if someone else changed it
```

Under heavy contention, CAS loops retry many times and waste work, which is why `LongAdder` and sharded counters exist. Lock-free algorithms also face the **ABA problem** (a value changes from A to B and back to A, so a CAS wrongly succeeds), solved with version counters or safe memory reclamation schemes (hazard pointers, epoch-based reclamation) — Book 23.

## How locks use this hardware

A mutex is built from atomics plus the operating system:

1. **Fast path**: one CAS on the lock word (e.g., 0 → 1). Uncontended lock + unlock costs ~20–50 ns.
2. **Spin briefly**: if the lock is held, spin a few hundred cycles (using `pause` on x86, `yield`/`wfe` on ARM) in case it is released soon.
3. **Sleep**: ask the kernel to put the thread to sleep until the lock is released — on Linux via the `futex` system call (Book 17). A sleep/wake cycle costs microseconds (context switches).

This is why a highly contended lock can destroy throughput: threads go to sleep and wake up constantly, and the line holding the lock word bounces between cores. Remedies: smaller critical sections, sharded locks (`ConcurrentHashMap` historically used lock striping), read-write locks for read-mostly data, or lock-free designs.

## NUMA: Non-Uniform Memory Access

On machines with more than one CPU socket (and on some large single-socket chips such as AMD EPYC with multiple dies), memory is attached to specific sockets. Accessing memory attached to **your** socket is faster than reaching across the interconnect:

```text
$ numactl --hardware
available: 2 nodes (0-1)
node 0 cpus: 0-47 96-143
node 0 size: 386 GB
node 1 cpus: 48-95 144-191
node 1 size: 387 GB
node distances:
node   0   1
  0:  10  21
  1:  21  10
```

The distance matrix says remote access costs about 2.1× local. In practice remote latency is 1.5–2× and remote bandwidth is lower.

Linux allocates memory on the node where a thread **first touches** it (first-touch policy). Problems arise when:

- One thread initializes a huge array (all pages land on node 0), then threads on both sockets process it — half of them pay remote costs and node 0's memory bandwidth saturates.
- The scheduler moves a thread to the other socket after its memory was allocated.

Tools and fixes:

| Tool / setting | Purpose |
|---|---|
| `numactl --cpunodebind=0 --membind=0 ./app` | Run entirely on one node |
| `numactl --interleave=all` | Spread pages across nodes (good for large shared caches) |
| `numastat -p <pid>` | Where a process's memory lives |
| Parallel initialization | Each thread first-touches the data it will process |
| JVM `-XX:+UseNUMA` | NUMA-aware heap allocation for the Parallel and G1 collectors |
| Run one process per socket | Common for databases and caches (e.g., Redis instances pinned per node) |

Cloud VMs that span sockets expose NUMA topology too (`lscpu` shows "NUMA node(s)"). Very large instances behave differently from small ones for this reason.

## Scaling limits: Amdahl and the Universal Scalability Law

Book 07 introduced **Amdahl's law**: if a fraction *s* of the work is serial, the speedup on *N* cores is at most 1 / (s + (1 − s)/N). With 5% serial work, 64 cores give at most 15.4× speedup.

Coherence makes it worse. Neil Gunther's **Universal Scalability Law** adds a term for **crosstalk** (the cost of keeping shared data consistent, which grows with N²):

```text
Throughput(N) = N / (1 + α(N − 1) + βN(N − 1))
α = contention (serialization), β = coherence (crosstalk)
```

With any β > 0, throughput eventually **decreases** as you add cores — exactly what you observe when a contended lock or shared counter limits a service. Fitting this curve to load-test data (Book 07) tells you whether adding cores will help.

## Practical checklist for multicore code

1. Measure how throughput scales from 1 to N threads before optimizing anything.
2. Look for shared writes: global counters, shared queues, locks, reference counts (atomic reference counting in `Arc`/`shared_ptr` is a shared write on every copy).
3. Check for false sharing with `perf c2c`; pad independently written hot fields.
4. Use the highest-level correct primitive (locks, channels, concurrent collections); hand-written lock-free code is for specialists and needs testing on ARM.
5. Pin and partition on NUMA machines for latency-critical services.
6. Remember SMT: two hardware threads on one core do not double performance.

## What comes next

Multicore runs different instruction streams in parallel. Another kind of parallelism applies one operation to many values at once. Chapter 6 covers SIMD instructions and GPUs.

!!! summary "Chapter summary"
    - Cache coherence (MESI and variants) keeps per-core cached copies consistent at 64-byte line granularity; moving a line between cores costs ~40–200 ns.
    - False sharing makes independent variables on one line contend; pad hot, independently written data. Contended shared writes do not scale; shard instead.
    - Hardware reorders memory operations: x86 is TSO, ARM/RISC-V are weaker. Use language atomics and acquire/release or locks; data races are bugs.
    - Atomic RMW instructions (`lock xadd`, CAS) underpin locks and lock-free code; contended atomics are slow.
    - Mutexes = atomic fast path + brief spin + kernel futex sleep.
    - NUMA makes memory location matter on multi-socket and multi-die machines; use first-touch, pinning, and `numactl`.
    - Amdahl's law and the USL explain why adding cores can reduce throughput.

!!! exercise "Exercises"
    1. Run the false-sharing program with and without `_Alignas(64)`. Then run `perf c2c record` / `perf c2c report` on the slow version and find the contended line.
    2. Benchmark `AtomicLong.incrementAndGet` against `LongAdder.increment` with 1, 2, 4, 8 and 16 threads using JMH.
    3. Write the store-buffer litmus test (`x = 1; r1 = y` / `y = 1; r2 = x`) in C with relaxed atomics and run it 10 million times; count outcomes where both are 0.
    4. On a multi-socket or large cloud machine, run a memory bandwidth benchmark (e.g., STREAM) with `numactl --membind=0` and `--membind=1` from a CPU on node 0. Compare.
    5. Fit the Universal Scalability Law to throughput measurements of a service at 1–32 threads (you can use a spreadsheet). What are α and β?

!!! quiz "Quiz"
    1. Two threads increment a shared counter with `count++` (not atomic). Explain why the final count is less than expected at the instruction level.
    2. Why is an atomic increment on a heavily shared counter slow, and what design avoids it?
    3. Why does double-checked locking without proper memory ordering break?
    4. A program is 90% parallelisable. What is the maximum speedup on 16 cores according to Amdahl's law?
    5. On a two-socket server, a database thread on socket 0 reads memory allocated on socket 1. What is the cost, and how is it avoided?
