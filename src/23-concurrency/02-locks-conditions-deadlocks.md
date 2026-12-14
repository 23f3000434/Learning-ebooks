# Locks, Condition Variables, Semaphores and Deadlocks

## Where we are

Chapter 1 showed why shared state needs synchronisation. This chapter covers the tools: mutexes (and what makes them fast or slow), read-write locks, condition variables for waiting on state, semaphores, latches and barriers, and deadlock with its prevention and detection. It extends Book 17, Chapter 3 to application code.

Ideas this chapter uses:

- **Contention**: several threads wanting the same lock at the same time.
- **Invariant**: a condition on shared state that must hold whenever the lock is not held.
- **Lock ordering**: always acquiring locks in one global order to prevent deadlock (Book 17, Chapter 3).

## The problem

Adding a lock fixes a race; then throughput collapses because 32 threads queue on that one lock. A producer–consumer queue occasionally loses a wake-up and a worker sleeps forever. Two services deadlock once a week. A high-priority thread waits behind a low-priority one (the Mars Pathfinder rover reset repeatedly in 1997 for this reason). Locks are the most common synchronization tool, and using them well requires knowing how they work and fail.

## First principle: a lock serializes access to shared state; correctness requires every access to hold the same lock, and performance requires holding it briefly and rarely contending for it

## Mutexes

A **mutex** (mutual exclusion lock) allows one owner at a time. Everything done while holding it appears atomic to other threads that use the same mutex, and unlocking **releases** all writes made inside (happens-before the next lock acquisition — Chapter 1).

```go
type Account struct {
    mu      sync.Mutex
    balance int64
}

func (a *Account) Withdraw(amount int64) error {
    a.mu.Lock()
    defer a.mu.Unlock()               // released on every return path, including panics
    if a.balance < amount {
        return ErrInsufficientFunds
    }
    a.balance -= amount               // check and act inside one critical section
    return nil
}
```

Language forms: `synchronized` and `ReentrantLock` (Java), `std::mutex` with `std::lock_guard`/`std::scoped_lock` (C++), `threading.Lock` with `with` (Python), `std::sync::Mutex<T>` in Rust — which **wraps the data it protects**, so the data is only reachable through the guard:

```rust
use std::sync::{Arc, Mutex};
let balance = Arc::new(Mutex::new(100_i64));
{
    let mut b = balance.lock().unwrap();     // MutexGuard: unlocks when dropped
    *b -= 30;
}                                            // forgetting to lock is a compile error, not a race
```

### How mutexes are implemented

A modern mutex is an atomic word plus a kernel wait queue:

1. **Fast path**: compare-and-swap the word from "unlocked" to "locked" in user space — ~10–25 ns uncontended, no system call.
2. **Spin briefly** if it is held (the holder may release soon) — adaptive spinning.
3. **Slow path**: mark "contended" and sleep in the kernel (Linux **futex** — Book 17, Chapter 3); the unlocker wakes a waiter.

Contended locks cost microseconds (context switches, cache-line transfers between cores). Under heavy contention, throughput can drop below single-threaded speed.

### Reentrancy and fairness

- **Reentrant** locks (Java `synchronized`, `ReentrantLock`, Python `RLock`) can be acquired again by the owning thread; Go's `sync.Mutex` and Rust's `Mutex` are not (re-locking deadlocks or panics).
- **Fair** locks grant access in arrival order (no starvation, lower throughput); default locks are unfair for throughput, which can starve unlucky threads. Go's mutex switches to starvation mode when a waiter waits more than 1 ms.

## Read-write locks

A **read-write lock** allows many concurrent readers or one writer. It helps only when reads dominate and critical sections are long enough to outweigh the extra bookkeeping; for very short critical sections, a plain mutex is often faster because RW locks still write to a shared counter on every read lock (cache-line contention). Writer starvation and reader-to-writer upgrade deadlocks are common pitfalls. Alternatives for read-mostly data: `StampedLock` optimistic reads (Java), **RCU** (read-copy-update: readers take no lock; writers publish a new copy and free the old one after all readers finish — heavily used in the Linux kernel), and copy-on-write snapshots with an atomic reference swap.

!!! challenge "Checkpoint: a bounded blocking queue"
    Implement a bounded blocking queue with one mutex and two condition variables (`notFull`, `notEmpty`), and test it with 4 producers and 4 consumers moving 1 million items. You are ready to continue if all items arrive exactly once, nothing deadlocks, and your waits are in `while` loops.

## Condition variables

Threads often need to wait until a **condition** becomes true (queue not empty, buffer not full). A **condition variable** lets a thread atomically release a mutex and sleep until notified:

```python
import threading
from collections import deque

class BoundedQueue:
    def __init__(self, capacity):
        self.items, self.capacity = deque(), capacity
        self.lock = threading.Lock()
        self.not_empty = threading.Condition(self.lock)
        self.not_full = threading.Condition(self.lock)

    def put(self, item):
        with self.lock:
            while len(self.items) >= self.capacity:   # WHILE, not IF
                self.not_full.wait()                   # releases lock, sleeps, re-acquires on wake
            self.items.append(item)
            self.not_empty.notify()

    def get(self):
        with self.lock:
            while not self.items:
                self.not_empty.wait()
            item = self.items.popleft()
            self.not_full.notify()
            return item
```

Rules:

- Always wait in a **`while` loop** re-checking the condition: wake-ups can be **spurious** (allowed by POSIX and Java), and another thread may consume the item between notification and wake-up.
- Change the condition and notify **while holding the lock** (or at least change it under the lock) — otherwise a **lost wake-up** occurs: the waiter checks the condition, the notifier changes it and notifies before the waiter sleeps, and the waiter sleeps forever.
- `notify` wakes one waiter; `notify_all` wakes all (safer when waiters wait for different conditions on the same condition variable).

In practice, use ready-made **blocking queues** (`queue.Queue`, `ArrayBlockingQueue`, Go buffered channels) rather than hand-written condition variable code.

## Semaphores, latches and barriers

| Primitive | Semantics | Use |
|---|---|---|
| **Counting semaphore** | Counter of permits; `acquire` blocks at 0 | Limit concurrency: at most 10 concurrent calls to a downstream API, at most N database connections |
| Binary semaphore | 0/1 permits (no ownership, unlike a mutex) | Signalling between threads |
| **Countdown latch** / `WaitGroup` | Wait until N events have happened | Wait for all workers to finish (`sync.WaitGroup`, `CountDownLatch`) |
| **Barrier** | N threads wait until all arrive, then proceed together | Phased parallel algorithms (simulations, iterative solvers) |
| **Once** | Run initialization exactly once | `sync.Once`, `std::call_once`, `OnceLock` |

```python
import asyncio
limit = asyncio.Semaphore(10)                  # at most 10 concurrent requests to the payment API
async def charge(order):
    async with limit:
        return await payment_client.charge(order)
```

## Deadlock

A **deadlock** occurs when threads wait for each other in a cycle. Four conditions are all necessary (Coffman, 1971):

1. **Mutual exclusion**: resources are held exclusively.
2. **Hold and wait**: a thread holds one resource while waiting for another.
3. **No preemption**: resources cannot be taken away.
4. **Circular wait**: a cycle of threads each waiting for the next.

Break any one to prevent deadlock. The practical techniques:

| Technique | Breaks | Example |
|---|---|---|
| **Global lock ordering** | Circular wait | Always lock accounts in ascending ID order in a transfer |
| Lock everything at once | Hold and wait | `std::scoped_lock(m1, m2)` uses a deadlock-avoidance algorithm |
| **Try-lock with timeout**, back off and retry | No preemption | `tryLock(50, ms)`; release all and retry with jitter |
| Avoid nested locks; don't call unknown code (callbacks, listeners) while holding a lock | Hold and wait | Copy data under lock, call callbacks after releasing |
| Lock-free or message-passing designs | Mutual exclusion | Actors, channels (Chapter 5) |

```go
func Transfer(from, to *Account, amount int64) {
    first, second := from, to
    if to.ID < from.ID {                     // consistent global order by ID
        first, second = to, from
    }
    first.mu.Lock(); defer first.mu.Unlock()
    second.mu.Lock(); defer second.mu.Unlock()
    from.balance -= amount
    to.balance += amount
}
```

### Diagnosing deadlocks

| Platform | Tool |
|---|---|
| Java | `jstack <pid>` or `jcmd <pid> Thread.print` — prints "Found one Java-level deadlock" with the cycle |
| Go | All goroutines asleep → runtime panics "fatal error: all goroutines are asleep - deadlock!"; partial deadlocks: `SIGQUIT` or `/debug/pprof/goroutine?debug=2` stack dumps |
| C/C++ | `gdb -p <pid>` → `thread apply all bt`; ThreadSanitizer's lock-order-inversion detection |
| Python | `py-spy dump --pid <pid>`; `faulthandler.dump_traceback_later` |
| Databases | Deadlock detector errors (Book 21, Chapter 5) |

Lock-order inversion detectors (TSan, Linux kernel's **lockdep**) report potential deadlocks even when the bad interleaving did not happen during the test — far more useful than waiting for a real hang.

## Livelock, starvation and priority inversion

- **Livelock**: threads keep reacting to each other without progress (two threads repeatedly try-lock, back off and retry in lockstep). Fix with randomized backoff.
- **Starvation**: a thread never gets the resource (unfair locks, reader-preferring RW locks with continuous readers).
- **Priority inversion**: a high-priority thread waits for a lock held by a low-priority thread, which is preempted by medium-priority threads. On the **Mars Pathfinder** (1997), this triggered watchdog resets of the spacecraft; engineers enabled **priority inheritance** on the mutex remotely (the low-priority holder temporarily inherits the high priority). Real-time systems use priority inheritance or priority ceiling protocols (`PTHREAD_PRIO_INHERIT`).

## Lock contention and how to reduce it

Symptoms: CPU underused while latency rises; many threads in `BLOCKED`/`WAITING` state; profilers showing time in `futex` or lock acquisition.

Measure: Java Flight Recorder "Java Monitor Blocked" events, async-profiler `-e lock`; Go `pprof` mutex and block profiles (`runtime.SetMutexProfileFraction`); Linux `perf lock`, `offcputime` (Book 18).

Reduce:

| Technique | Example |
|---|---|
| Shorter critical sections | Compute outside the lock; only swap the result in |
| **Lock striping / sharding** | N locks for N segments by hash of key (old `ConcurrentHashMap` used 16 segments; caches often shard into 256 shards) |
| Per-thread or per-core data merged later | `LongAdder` (Java) keeps per-cell counters summed on read — far faster than `AtomicLong` under contention |
| Read-mostly structures | Copy-on-write, RCU, immutable snapshots |
| Batching | Acquire once, process many items |
| Avoid shared mutable state entirely | Partition work by key so each thread owns a subset |

## What comes next

Locks make threads wait. Atomic instructions let threads coordinate without waiting, at the cost of much harder reasoning. Chapter 3 covers atomics, memory ordering and lock-free programming.

!!! summary "Chapter summary"
    - Mutexes serialize critical sections and create happens-before edges; implement with a user-space atomic fast path and futex slow path; contended locks are expensive.
    - Rust's `Mutex<T>` binds data to its lock; know reentrancy and fairness behaviour of your platform's locks.
    - Read-write locks help only for read-heavy, longer critical sections; RCU and copy-on-write serve read-mostly data.
    - Condition variables require while-loop waits and state changes under the lock; prefer ready-made blocking queues.
    - Semaphores limit concurrency; latches, WaitGroups, barriers and Once coordinate phases.
    - Deadlock needs four conditions; prevent it with lock ordering, all-at-once locking, try-lock with backoff, and no foreign calls under locks; diagnose with thread dumps and lock-order detectors.
    - Livelock, starvation and priority inversion (Mars Pathfinder) are related hazards; measure and reduce contention with shorter sections, striping, per-core counters and partitioning.

!!! exercise "Exercises"
    1. Implement the account transfer without lock ordering, create a deadlock with two goroutines/threads, capture a thread dump, then fix it with ordering.
    2. Benchmark a counter protected by a mutex, an atomic, and a `LongAdder` (or sharded counters in Go) with 1, 4, 16 and 64 threads.
    3. Write a bounded queue with condition variables using `if` instead of `while`, find a test that breaks it, then fix it.
    4. Use a semaphore to cap concurrent outbound HTTP requests at 20 and verify with a local server that counts concurrent requests.
    5. Use Go's mutex profile or async-profiler's lock mode on a contended service and identify the hottest lock.

!!! quiz "Quiz"
    1. Why can a read-write lock be slower than a plain mutex for short read sections?
    2. Why must you not call external code (callbacks, network) while holding a lock?
    3. What is the difference between `notify` and `notifyAll`, and when is `notify` unsafe?
    4. Give two ways to prevent deadlock other than lock ordering.
    5. What is lock convoying?
