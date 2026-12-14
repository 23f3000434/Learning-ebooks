# Atomics, Memory Ordering and Lock-Free Programming

## Where we are

Chapter 2 covered blocking synchronisation. This chapter covers atomic operations (load, store, compare-and-swap, fetch-add), memory ordering annotations (relaxed, acquire, release, sequentially consistent), reference counting, lock-free data structures and their hazards (ABA, memory reclamation). It is the software side of Book 16, Chapter 5.

Ideas this chapter uses:

- **Compare-and-swap (CAS)**: atomically replace a value only if it still equals an expected value (Book 16, Chapter 5).
- **Acquire and release**: orderings that make writes before a release visible to a thread that acquires the same variable.
- **Progress guarantee**: blocking, lock-free (some thread always progresses) or wait-free (every thread progresses).

## The problem

A metrics library adds 50 ns to every request because each counter increment takes a lock. A trading system needs a queue between threads with sub-microsecond latency. A reference-counted object is freed while another thread still reads it. Atomics and lock-free algorithms address these, but they are among the most error-prone tools in programming: they require precise knowledge of memory ordering and subtle problems like ABA and safe memory reclamation.

## First principle: atomic instructions make a single read-modify-write indivisible at the hardware level, and memory-ordering annotations decide which other memory operations become visible with it

## Atomic operations

CPUs provide instructions that read, modify and write a memory location indivisibly:

| Operation | Semantics | x86-64 instruction |
|---|---|---|
| Atomic load/store | Read/write without tearing | `mov` (aligned) |
| Fetch-and-add | Return old value, add | `lock xadd` |
| Exchange | Set new value, return old | `xchg` |
| **Compare-and-swap (CAS)** | If value == expected, set to new; report success | `lock cmpxchg` |
| Load-linked / store-conditional | ARM/RISC-V primitives for CAS-like operations | `ldxr`/`stxr`; ARMv8.1 LSE adds `cas`, `ldadd` |

The `lock` prefix gives the core exclusive ownership of the cache line for the instruction. Uncontended atomic increments cost ~5–20 ns; contended ones on a cache line bouncing between cores cost 50–100+ ns each, and scale badly with core count.

```java
AtomicLong requests = new AtomicLong();
requests.incrementAndGet();                         // lock xadd

// CAS loop: atomically update to the max
AtomicLong maxLatency = new AtomicLong();
void record(long latency) {
    long cur;
    do {
        cur = maxLatency.get();
        if (latency <= cur) return;
    } while (!maxLatency.compareAndSet(cur, latency));   // retry if someone changed it meanwhile
}
```

The **CAS loop** is the core pattern of lock-free programming: read the current value, compute the new value, and install it only if nothing changed; otherwise retry.

## Memory ordering

Atomics also control **ordering** of surrounding memory operations (Chapter 1). C++ and Rust expose the levels explicitly:

| Ordering | Guarantee | Typical use |
|---|---|---|
| `relaxed` | Atomicity only; no ordering with other operations | Statistics counters, IDs |
| `acquire` (loads) | Later reads/writes in this thread cannot move before this load | Reading a flag that guards data |
| `release` (stores) | Earlier reads/writes cannot move after this store | Publishing data, then setting a flag |
| `acq_rel` | Both, for read-modify-write | Lock implementations, reference counts |
| `seq_cst` (default) | Acquire/release + a single total order of all seq_cst operations | When unsure; default in C++, Java `volatile`, Go `sync/atomic` |

Message passing with release/acquire:

```cpp
#include <atomic>
#include <thread>

int data = 0;                                  // ordinary variable
std::atomic<bool> ready{false};

void producer() {
    data = 42;                                         // (1)
    ready.store(true, std::memory_order_release);      // (2) release: (1) is visible to whoever acquires (2)
}

void consumer() {
    while (!ready.load(std::memory_order_acquire)) {}  // (3) acquire
    assert(data == 42);                                // guaranteed: (1) happens-before (4)
}
```

With `relaxed` on both, the consumer could see `ready == true` and still read `data == 0` on ARM. On x86, ordinary loads and stores already have acquire/release semantics, so such bugs often hide until code runs on ARM. Use `seq_cst` unless profiling proves a weaker order matters and you can justify it.

**Fences** (`std::atomic_thread_fence`, `VarHandle.fullFence()`) order operations without an atomic variable; mostly needed in low-level libraries.

!!! challenge "Checkpoint: a CAS loop"
    Implement an atomic "update maximum" with a CAS retry loop (read current, compute max, CAS, retry on failure) in Java, Go, Rust or C++, and test it with 8 threads. You are ready to continue if the result is always the true maximum, and you can explain why the loop must re-read the value after a failed CAS.

## Reference counting

Shared ownership (`std::shared_ptr`, Rust `Arc`, Swift ARC, CPython object refcounts) uses atomic counters:

```rust
use std::sync::Arc;
let config = Arc::new(load_config());
for _ in 0..8 {
    let c = Arc::clone(&config);           // atomic increment (relaxed)
    std::thread::spawn(move || use_config(&c));   // drop → atomic decrement (release); last one frees (acquire fence)
}
```

Cost: every clone and drop is an atomic operation on a shared cache line — passing `Arc`s around in hot loops causes contention. Rust's `Rc` (non-atomic) is faster but cannot cross threads (the compiler enforces it via `Send`). CPython's free-threaded build uses **biased reference counting** (cheap non-atomic counts for the owning thread) to avoid this cost.

## Lock-free data structures

**Lock-free**: some thread always makes progress even if others are delayed (no thread can block others by being descheduled while holding a lock). **Wait-free**: every thread makes progress in a bounded number of steps. Both avoid lock convoys and priority inversion, and are usable from signal handlers or real-time threads.

### Treiber stack

```cpp
template <typename T>
class LockFreeStack {
    struct Node { T value; Node* next; };
    std::atomic<Node*> head{nullptr};
public:
    void push(T v) {
        Node* n = new Node{std::move(v), head.load(std::memory_order_relaxed)};
        while (!head.compare_exchange_weak(n->next, n,
                   std::memory_order_release, std::memory_order_relaxed)) {}
        // on failure, compare_exchange updates n->next to the current head; retry
    }
    bool pop(T& out) {
        Node* old = head.load(std::memory_order_acquire);
        while (old && !head.compare_exchange_weak(old, old->next,
                   std::memory_order_acquire, std::memory_order_acquire)) {}
        if (!old) return false;
        out = std::move(old->value);
        // delete old;   ← UNSAFE: another thread may still be reading old->next (see below)
        return true;
    }
};
```

### The ABA problem

Thread 1 reads head = A (with A.next = B) and is preempted. Thread 2 pops A, pops B, pushes A again (the same address, reused). Thread 1 resumes: CAS(head, A → B) **succeeds** because head is A again — but B was freed. The structure is corrupted.

Solutions:

- **Tagged pointers / version counters**: CAS a (pointer, counter) pair using double-width CAS (`cmpxchg16b`) or spare pointer bits; the counter changes on every update.
- **Safe memory reclamation**: never free a node while another thread might access it:

| Scheme | Idea | Used by |
|---|---|---|
| **Hazard pointers** | Threads publish pointers they are about to dereference; a node is freed only when no hazard pointer references it | Folly, C++26 `std::hazard_pointer` |
| **Epoch-based reclamation** | Threads announce the epoch they are in; nodes retired in epoch e are freed when all threads have passed e | Rust `crossbeam-epoch` |
| RCU | Readers run in read-side critical sections; writers wait for a grace period | Linux kernel, `liburcu` |
| Garbage collection | The GC proves no references remain | Java, Go, C# — why lock-free structures are much easier to write there |

### Queues used in practice

| Structure | Producers/consumers | Where |
|---|---|---|
| SPSC ring buffer | One producer, one consumer; only two indices, acquire/release ordering | Audio, logging, LMAX Disruptor, `io_uring` rings |
| Michael–Scott queue | MPMC lock-free linked queue | Java `ConcurrentLinkedQueue` |
| Bounded MPMC ring (Vyukov) | Per-slot sequence numbers | crossbeam `ArrayQueue`, many C++ libraries |
| Work-stealing deque (Chase–Lev) | Owner pushes/pops at one end, thieves steal at the other | Go scheduler, Tokio, Java ForkJoinPool, Rayon (Chapter 6) |

A single-producer single-consumer ring buffer shows how little is needed when ownership is clear:

```rust
use std::sync::atomic::{AtomicUsize, Ordering};
use std::cell::UnsafeCell;

pub struct Spsc<T, const N: usize> {        // N must be a power of two
    buf: [UnsafeCell<Option<T>>; N],
    head: AtomicUsize,                       // next slot to read (consumer-owned)
    tail: AtomicUsize,                       // next slot to write (producer-owned)
}
unsafe impl<T: Send, const N: usize> Sync for Spsc<T, N> {}

impl<T, const N: usize> Spsc<T, N> {
    pub fn push(&self, v: T) -> Result<(), T> {           // producer thread only
        let tail = self.tail.load(Ordering::Relaxed);
        if tail - self.head.load(Ordering::Acquire) == N { return Err(v); }   // full
        unsafe { *self.buf[tail & (N - 1)].get() = Some(v); }
        self.tail.store(tail + 1, Ordering::Release);      // publish the slot
        Ok(())
    }
    pub fn pop(&self) -> Option<T> {                       // consumer thread only
        let head = self.head.load(Ordering::Relaxed);
        if head == self.tail.load(Ordering::Acquire) { return None; }          // empty
        let v = unsafe { (*self.buf[head & (N - 1)].get()).take() };
        self.head.store(head + 1, Ordering::Release);      // free the slot
        v
    }
}
```

(Construction is omitted; production code uses crates like `rtrb` or `crossbeam` and pads `head` and `tail` onto separate cache lines.)

## False sharing

Two independent variables on the **same 64-byte cache line**, written by different cores, cause the line to bounce between cores even though no data is shared logically:

```c
struct { long a; long b; } counters;      // a and b share a cache line
// thread 1 increments counters.a, thread 2 increments counters.b → each write invalidates the other core's copy
```

Measured effect: two threads incrementing adjacent counters can run 5–10× slower than with counters on separate lines. Fix with padding/alignment: `alignas(64)` in C++ (or `std::hardware_destructive_interference_size`), `@Contended` in Java (JDK-internal; used by `LongAdder` cells), `crossbeam::CachePadded` in Rust, manual padding arrays in Go. `perf c2c` on Linux finds false sharing by reporting cache lines with heavy cross-core traffic.

## When to use what

| Need | Tool |
|---|---|
| Counter for metrics | Relaxed atomic, or per-thread/striped counters (`LongAdder`) under contention |
| Flag or one-time publication | Atomic with release/acquire, or `Once`/`OnceLock` |
| Configuration hot-swap (read-mostly) | Atomic reference to an immutable snapshot (`AtomicReference`, `arc-swap`) |
| Shared map | Concurrent map from a well-tested library |
| Queue between threads | Library channel or queue (crossbeam, `java.util.concurrent`, Go channels) |
| Custom lock-free structure | Only with strong reason, expert review, model checking (Loom, CDSChecker, `jcstress`) and TSan |

Lock-free does not automatically mean faster: CAS loops under heavy contention can perform worse than a good mutex, and correctness costs are high. The usual answer is a **well-tested library** plus designs that avoid sharing.

## What comes next

Threads are one way to run many tasks. Another is to run many tasks on few threads, suspending them while they wait for I/O. Chapter 4 covers event loops and async/await across languages.

!!! summary "Chapter summary"
    - Atomic instructions (fetch-add, exchange, CAS, LL/SC) make single-variable updates indivisible; contended atomics are expensive because cache lines bounce.
    - CAS loops implement lock-free updates; memory orderings (relaxed, acquire, release, acq_rel, seq_cst) control visibility; release/acquire implements safe publication; prefer seq_cst unless justified.
    - Atomic reference counting costs a shared atomic per clone/drop.
    - Lock-free (some thread progresses) and wait-free (every thread progresses) structures avoid lock hazards but face ABA and safe memory reclamation (tagged pointers, hazard pointers, epochs, RCU, GC).
    - Practical lock-free structures: SPSC rings, Michael–Scott queues, Vyukov MPMC rings, Chase–Lev work-stealing deques.
    - False sharing makes independent variables contend; pad to cache lines and detect with `perf c2c`.
    - Use library primitives; write custom lock-free code only with model checking and expert review.

!!! exercise "Exercises"
    1. Implement the release/acquire flag example with `relaxed` orderings and run it under a model checker such as Rust's `loom` to find the failing interleaving.
    2. Benchmark two threads incrementing adjacent counters vs cache-line-padded counters; confirm with `perf c2c`.
    3. Implement a Treiber stack in Rust using `crossbeam-epoch` for memory reclamation and stress-test it with 8 threads.
    4. Use `jcstress` (Java) to run the store-buffer litmus test and observe which outcomes occur on your hardware.
    5. Replace a mutex-protected configuration object in a service with an atomic reference to immutable snapshots, and measure read latency under concurrent reloads.

!!! quiz "Quiz"
    1. Explain the ABA problem in a lock-free stack and one solution.
    2. Why is `memory_order_relaxed` sufficient for a statistics counter but not for publishing a pointer to new data?
    3. Why can freeing memory in a lock-free structure be hard, and what techniques address it?
    4. Why is `Arc` (atomic reference counting) slower than `Rc` in Rust?
    5. When is a lock-free structure not worth it?
