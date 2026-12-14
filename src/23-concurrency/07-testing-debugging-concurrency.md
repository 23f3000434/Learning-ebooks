# Testing, Debugging and Profiling Concurrent Code

## Where we are

Chapters 1–6 covered how to write concurrent code. This final chapter covers how to find its bugs: dynamic race detectors (ThreadSanitizer, Go's `-race`), systematic concurrency testing (loom, jcstress), stress and soak tests, debugging deadlocks and livelocks from thread dumps, and profiling lock contention. It applies Book 22, Chapter 8's idea of generating rare interleavings deliberately.

Ideas this chapter uses:

- **Happens-before**: the ordering relation that race detectors track (Chapter 1).
- **Thread dump**: a snapshot of every thread's stack (Book 17, Chapter 3).
- **Off-CPU time**: time threads spend waiting rather than running (Book 17, Chapter 6).

## The problem

A test passes 999 times and fails once. A production service hangs every few days and recovers on restart, leaving no stack trace. Adding a `print` statement makes the bug disappear. Concurrency bugs depend on timing, so ordinary testing rarely triggers them and ordinary debugging changes the timing. Specialized tools detect races and deadlocks deterministically or systematically.

## First principle: do not wait for bad interleavings to happen by chance — detect races from the happens-before relation, explore interleavings systematically, and design code so that bugs are impossible or obvious

## Dynamic race detectors

Race detectors instrument memory accesses and synchronization at runtime and report **unsynchronized conflicting accesses** even if the bad interleaving did not produce a wrong result in that run:

| Tool | Languages | Use |
|---|---|---|
| **ThreadSanitizer (TSan)** | C, C++, Rust (nightly `-Zsanitizer=thread`), Swift | `clang -fsanitize=thread -g`; ~5–15× slowdown, 5–10× memory |
| **Go race detector** (built on TSan) | Go | `go test -race ./...`, `go run -race`; run in CI and in staging |
| Helgrind, DRD (Valgrind) | C, C++ | Slower; also report lock-order problems |
| Java: none standard; `jcstress` for litmus tests | Java | Concurrency stress tests of specific code under different JIT and hardware orders |

A TSan report shows both accesses with stacks:

```text
WARNING: ThreadSanitizer: data race (pid=48211)
  Write of size 8 at 0x55d4c8e0a010 by thread T2:
    #0 work counter.c:8
  Previous write of size 8 at 0x55d4c8e0a010 by thread T1:
    #0 work counter.c:8
  Location is global 'counter' of size 8 at 0x55d4c8e0a010
```

Run race detectors on the **test suite and load tests** — they only see the code paths that execute. A race-detector-clean CI is a cheap, high-value practice in Go and C++ projects.

!!! challenge "Checkpoint: catch a race with a detector"
    Run your unsynchronised counter from Chapter 1 under a race detector: `go run -race` for Go, or compile C/C++ with `-fsanitize=thread`. You are ready to continue if the detector reports the race with both stack traces, and reports nothing after your fix.

## Systematic concurrency testing

Instead of hoping the scheduler hits a bad interleaving, control the scheduler and **enumerate** interleavings:

| Tool | Language | Approach |
|---|---|---|
| **Loom** | Rust | Replaces `std::sync` types in tests with model versions; exhaustively explores interleavings and memory-ordering outcomes (C11 model) of small tests |
| **Shuttle** | Rust (AWS) | Randomized scheduling with probabilistic guarantees (PCT algorithm); scales to bigger tests than Loom |
| CHESS | .NET (research, Microsoft) | Systematic exploration with preemption bounding |
| `jcstress` | Java | Runs litmus tests across JIT modes and architectures, reports which outcomes appeared |
| Lincheck | Kotlin/Java (JetBrains) | Checks linearizability of concurrent data structures against a sequential specification, with model checking |
| Coyote | .NET | Controlled testing of async code and actors |
| Deterministic simulation | Any (Book 22, Chapter 8) | Whole-system seed-controlled execution |

A Loom test:

```rust
#[test]
fn concurrent_increments_are_not_lost() {
    loom::model(|| {
        let counter = loom::sync::Arc::new(loom::sync::atomic::AtomicUsize::new(0));
        let handles: Vec<_> = (0..2).map(|_| {
            let c = counter.clone();
            loom::thread::spawn(move || {
                let v = c.load(Ordering::SeqCst);   // BUG: load + store instead of fetch_add
                c.store(v + 1, Ordering::SeqCst);
            })
        }).collect();
        for h in handles { h.join().unwrap(); }
        assert_eq!(counter.load(Ordering::SeqCst), 2);   // Loom finds the interleaving where this fails
    });
}
```

Key insight from research (Musuvathi et al.): most concurrency bugs need only **a small number of preemptions** (often 1–3) at the right places, so bounded exploration finds them efficiently.

## Stress and soak testing

When systematic tools do not apply (whole services, external dependencies):

- Run concurrent operations at high load for long periods while **checking invariants** (totals conserved, no duplicates, no lost items).
- Increase the chance of rare interleavings: more threads than cores, random `sleep`/yield injection at synchronization points (`GODEBUG=asyncpreemptoff`-style toggles, `-XX:+StressGCM`-type JVM flags in testing builds, Go's `-race` changes scheduling), running on machines with different core counts and architectures (x86 vs ARM).
- Record histories and check them for linearizability (Porcupine, Knossos — Book 22).

## Debugging hangs and deadlocks in production

Capture **all thread or task stacks** while the process is stuck:

| Platform | Command |
|---|---|
| Java | `jcmd <pid> Thread.print` (repeat 3 times, 5 s apart, to distinguish stuck from busy); for virtual threads: `jcmd <pid> Thread.dump_to_file -format=json out.json` |
| Go | `curl localhost:6060/debug/pprof/goroutine?debug=2`, or `kill -QUIT <pid>` (prints all goroutines and exits) |
| Python | `py-spy dump --pid <pid>` (no restart, no code change); `faulthandler` on `SIGUSR1` |
| Node.js | `node --inspect` + Chrome DevTools pause; `diagnostic report` (`process.report.writeReport()`); event-loop lag metrics |
| C/C++/Rust | `gdb -p <pid> -batch -ex "thread apply all bt"`; `eu-stack -p <pid>` |
| .NET | `dotnet-stack report -p <pid>`, `dotnet-dump` |
| Tokio | `tokio-console` shows tasks, their state, poll times and wakers |

Patterns to look for: many threads waiting on the same lock (find the holder and what *it* is waiting for), cycles (deadlock), all pool threads blocked on downstream I/O (pool exhaustion — Chapter 5), tasks never woken (lost wake-up, missing waker registration), and threads in `futex_wait` with no holder (a lock leaked on an error path).

## Profiling contention and off-CPU time

CPU profilers show where threads **run**; concurrency problems are often where threads **wait**:

| Tool | Shows |
|---|---|
| Off-CPU flame graphs (`offcputime`, Book 18) | Stacks where threads block, weighted by time |
| Java Flight Recorder + JMC | Monitor blocked/wait events, thread park, virtual thread pinning |
| async-profiler `-e lock`, `-e wall` | Lock contention; wall-clock profiles including waiting |
| Go `pprof` block and mutex profiles | Where goroutines block on channels/locks and which locks are contended |
| `perf lock`, `perf sched` | Kernel-level lock and scheduling latency |
| `perf c2c` | Cache-line contention and false sharing |
| `runqlat` | Time runnable threads wait for a CPU (CPU saturation or throttling) |

Wall-clock profiling is usually the most informative single view for latency problems in concurrent services: it shows the full picture of a request's time — running, waiting for locks, waiting for I/O.

## Designing for testability and correctness

The most effective concurrency practice is avoiding the need for cleverness:

1. **Minimize shared mutable state**: confinement, immutability, message passing (Chapters 1 and 5).
2. **Use high-level primitives**: concurrent collections, executors, channels, structured concurrency, database transactions — not hand-written locks and atomics.
3. **Encapsulate synchronization**: all locking inside one class/module with a documented invariant ("`balance` is guarded by `mu`"); annotate with `@GuardedBy` (Java, checked by Error Prone) or Clang's `GUARDED_BY` thread-safety analysis.
4. **Inject time, randomness and scheduling** (clocks, timers, executors) so tests can control them — e.g., virtual time in tests (`kotlinx-coroutines-test`, Tokio's `start_paused`, Go's `testing/synctest` (experimental in 1.24, stable in 1.25)).
5. **Make operations idempotent** so retries after timeouts are safe (Book 22).
6. **Choose languages and tools that prevent classes of bugs**: Rust's `Send`/`Sync` prevent data races at compile time; Go's race detector in CI; Clang thread-safety annotations; Java's `jcstress` for low-level code.
7. **Code review checklist**: What state is shared? Which lock guards it? What happens on cancellation, timeout and panic/exception paths? Are queues bounded? Can this block an event loop?

## What comes next

Book 23 is complete: you can write, reason about and test concurrent code across languages. Book 24 covers systems programming: writing low-level software in C and Rust, managing memory directly, and building tools close to the OS.

!!! summary "Chapter summary"
    - Race detectors (TSan, Go `-race`, Helgrind) find unsynchronized accesses from happens-before analysis; run them in CI on tests and load tests.
    - Systematic tools (Loom, Shuttle, Lincheck, jcstress, Coyote) explore interleavings and memory orders; most bugs need few preemptions.
    - Stress tests should check invariants and vary scheduling, core counts and architectures.
    - Debug hangs with full thread/goroutine/task dumps taken several times; look for lock holders, cycles, pool exhaustion and lost wake-ups.
    - Profile waiting, not just running: off-CPU and wall-clock profiles, lock and block profiles, `perf c2c`, `runqlat`.
    - Design to avoid bugs: no shared mutable state, high-level primitives, encapsulated and annotated locking, injectable time, idempotency, and languages and tools that rule out races.

!!! summary "Book 23 summary"
    You can now explain races, atomicity, visibility, reordering and memory models (happens-before, DRF-SC, x86 vs ARM); use mutexes, read-write locks, condition variables, semaphores and barriers correctly and prevent deadlocks, livelocks and priority inversion; apply atomics with the right memory ordering and understand lock-free structures, ABA, safe reclamation and false sharing; write non-blocking event-loop code in Node.js, Python and Rust with structured concurrency, cancellation and backpressure; choose between thread pools, virtual threads, goroutines and actors; reason about parallel speedup with Amdahl and Gustafson and use work stealing and data-parallel patterns; and test, debug and profile concurrent programs. Next: **Book 24 — Systems Programming with C and Rust**.

!!! exercise "Exercises"
    1. Add `go test -race` (or a TSan build) to a project's CI and fix any reported races.
    2. Write the buggy Loom test above, run it to see the failing interleaving, then fix it with `fetch_add`.
    3. Use Lincheck (or Porcupine with recorded histories) to check a concurrent queue implementation for linearizability.
    4. Create a deliberate pool-exhaustion hang in a service (slow downstream, small pool); diagnose it from thread dumps alone.
    5. Take an off-CPU or wall-clock profile of a concurrent service under load and identify the biggest source of waiting.

!!! quiz "Quiz"
    1. Why might a race never appear in tests but happen weekly in production?
    2. What can a dynamic race detector miss?
    3. A Java service hangs. Which tool shows whether it is deadlocked, and what do you look for?
    4. What is a livelock, and how does it differ from deadlock?
    5. How would you find out that lock contention is limiting throughput?
