# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## Race Conditions, Atomicity, Visibility and Memory Models

**Checkpoint.** `count++` is load, add, store; interleaved threads overwrite each other's results.

1. The compiler may hoist the read out of the loop, or the value may not be made visible. Use `volatile` (Java), `std::atomic` (C++), or a lock.
2. Two threads access the same memory location without synchronisation, at least one writing. C++ allows compilers to assume no data races (undefined behaviour); Java defines limited semantics (no out-of-thin-air values) but results can still be wrong.
3. Checking that a username is free, then inserting it; two requests can both pass the check. Use a unique constraint or an atomic insert.
4. If action A happens-before B, then B sees A's effects (and everything before A). It is established by locks, volatile/atomic accesses, thread start and join.
5. The GIL can switch threads between the bytecode instructions that load, add and store, so updates can still be lost.

## Locks, Condition Variables, Semaphores and Deadlocks

**Checkpoint.** `while` loops recheck the condition after wake-ups that may be spurious or stolen by another thread.

1. Reader count updates are themselves contended atomic writes, and the extra bookkeeping costs more than a short critical section.
2. The code may take a long time (holding up everyone) or try to take other locks (deadlock risk), and its behaviour is outside your control.
3. `notify` wakes one waiter, `notifyAll` all. `notify` is unsafe when waiters wait for different conditions on the same monitor: the wrong one may be woken and the signal lost.
4. Use `tryLock` with a timeout and back off; acquire all needed locks at once; or avoid nested locks altogether (single lock, message passing).
5. Many threads queue on a hot lock; each handoff causes a context switch, so throughput collapses to the rate of lock handoffs.

## Atomics, Memory Ordering and Lock-Free Programming

**Checkpoint.** After a failed CAS, another thread changed the value, so the computed new value must be recomputed from the fresh value.

1. A thread reads top A, is paused; others pop A, pop B, push A back; the CAS succeeds because top is A again, but A's next pointer is stale. Use tagged pointers (version counters) or safe memory reclamation.
2. A counter needs only atomicity, not ordering with other data. Publishing a pointer needs release (writer) and acquire (reader) so the data written before publication is visible.
3. Another thread may still be reading a node when it is removed. Hazard pointers, epoch-based reclamation or garbage collection delay freeing until no reader can hold it.
4. Each clone and drop is an atomic read-modify-write, which forces cache-line ownership transfers between cores; `Rc` uses plain increments.
5. When contention is low (a simple mutex is fast), when correctness risk outweighs the gain, or when the structure is not a measured bottleneck.

## Event Loops and Async/Await Across Languages

**Checkpoint.** A blocking call inside an async task blocks the whole event loop and every other task on it.

1. Async functions can be called only from async functions (or by blocking on them), so making one function async forces its callers to change too.
2. Nothing observes its rejection or exception; errors may be logged as "unhandled" or silently dropped.
3. Child tasks cannot outlive the scope that started them; errors propagate to the parent, and cancelling the parent cancels the children.
4. Cancellation should propagate to child tasks and stop I/O, releasing resources, with timeouts at boundaries; without it, abandoned work continues consuming resources and may cause side effects after the caller gave up.
5. Rust futures are lazy state machines driven by an executor (zero cost until used); JavaScript promises represent work already started by the runtime.

## Thread Pools, Virtual Threads, Goroutines, Channels and Actors

**Checkpoint.** A pool limits concurrency to its size; virtual threads and goroutines park cheaply while waiting.

1. CPU-bound: about the number of cores. I/O-bound: cores × (1 + wait time / compute time), validated by measurement, and limited by downstream capacity.
2. A virtual thread blocked while pinned to its carrier (historically inside `synchronized` blocks or native calls) holds the OS thread, reducing scalability; newer JDKs reduce this.
3. The sender blocks forever (a goroutine leak); if all goroutines block, the runtime reports a deadlock.
4. Actors share no memory, crash independently, and supervisors restart failed actors according to a strategy ("let it crash").
5. An unbounded queue grows without limit under overload, using memory and making latency unbounded; a bounded queue applies backpressure or rejects work.

## Parallel Programming: Speedup Laws, Work Stealing and Data Parallelism

**Checkpoint.** Plotting speedup reveals the limit quickly; the shape of the curve points to the cause.

1. 1 / 0.05 = 20×.
2. It assumes the problem size grows with the number of cores, so the parallel part dominates; it applies when more cores are used to solve bigger problems in the same time.
3. Each worker has its own deque of tasks; idle workers steal tasks from the other end of busy workers' deques, keeping all cores busy with little contention.
4. All cores share memory bandwidth; once it is saturated, extra cores just wait for memory.
5. Splitting, scheduling and combining work costs more than the computation for small inputs.

## Testing, Debugging and Profiling Concurrent Code

**Checkpoint.** Race detectors find races only on code paths that actually ran during the test.

1. Production has more cores, more load and different timing; the bad interleaving may require a rare scheduling window that tests never hit.
2. Races on code paths not executed during the run, and higher-level atomicity violations where each access is synchronised but the combination is not.
3. `jstack` (or `jcmd Thread.print`): it reports detected deadlocks; look for threads BLOCKED waiting for locks held by each other.
4. Threads keep changing state in response to each other without progressing (for example, both backing off and retrying at the same moments); in deadlock they are stuck waiting.
5. Profile lock wait time (Java Flight Recorder, async-profiler lock mode, Go mutex and block profiles, off-CPU flame graphs) and check whether throughput stops rising as threads increase while CPU is not saturated.
