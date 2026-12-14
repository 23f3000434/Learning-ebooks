# Thread Pools, Virtual Threads, Goroutines, Channels and Actors

## Where we are

Chapter 4 covered async/await. This chapter covers the alternatives: OS threads with bounded pools, Java 21's virtual threads, Go's goroutines and channels, and the actor model (Erlang, Akka). The cost of a waiting task decides which model fits. It connects to the Go and Node models compared in Book 17, Chapter 6.

Ideas this chapter uses:

- **Thread pool**: a fixed set of threads that run submitted tasks from a queue.
- **M:N scheduling**: many user-level tasks multiplexed onto fewer OS threads.
- **Message passing**: sharing data by sending messages instead of sharing memory.

## The problem

A Java service with a 200-thread pool stops responding when a downstream API slows down: all 200 threads are blocked waiting, and new requests queue. A Go service leaks 2 million goroutines over a week and runs out of memory. An Erlang system runs telecom switches with nine-nines availability by letting processes crash. Each concurrency model — thread pools, virtual threads, goroutines, actors — handles blocking, failure and communication differently.

## First principle: the cost of a waiting task decides the concurrency model — when waiting is cheap (virtual threads, goroutines, actors), write simple blocking code; when it is expensive (OS threads), bound and isolate it

## OS threads and thread pools

An OS thread is scheduled by the kernel (Book 17, Chapter 2): creation ~10–50 µs, a reserved stack (default 8 MB virtual on Linux, 1 MB for Java threads by default; actual memory used grows as touched), context switch ~1–5 µs. Creating a thread per task is wasteful; **thread pools** reuse a fixed set of threads fed by a queue.

```java
ExecutorService pool = new ThreadPoolExecutor(
    16, 16,                                   // core and max threads
    0L, TimeUnit.MILLISECONDS,
    new ArrayBlockingQueue<>(1_000),          // BOUNDED queue
    new ThreadPoolExecutor.CallerRunsPolicy() // when full: run in caller's thread (natural backpressure)
);
```

Sizing:

- **CPU-bound** work: threads ≈ number of cores (more only adds context switching).
- **I/O-bound** work: threads ≈ cores × (1 + wait time / compute time) — e.g., 8 cores, 90 ms waiting per 10 ms computing → ~80 threads. Little's law gives the same: concurrency needed = throughput × latency (1,000 req/s × 0.1 s = 100 in flight).

Failure modes:

| Problem | Cause | Fix |
|---|---|---|
| **Unbounded queues** (`Executors.newFixedThreadPool` uses `LinkedBlockingQueue` without bound) | Under overload, tasks pile up, latency grows without limit, memory exhausted | Bounded queues and rejection/backpressure |
| **Pool exhaustion by a slow dependency** | All threads blocked on one slow downstream | **Bulkheads**: separate pools per dependency; timeouts on every call |
| **Thread-pool deadlock** | Tasks in a pool wait for other tasks submitted to the same full pool | Do not block on futures from the same pool; use separate pools or async composition |
| Thread-local leaks | Thread-locals on pooled threads keep data forever (and leak across requests) | Clear in `finally`; avoid for request context |

!!! challenge "Checkpoint: 10,000 blocking tasks"
    Run 10,000 tasks that each sleep 1 second (simulating blocking I/O) with a fixed pool of 100 platform threads, then with virtual threads (Java 21) or goroutines. You are ready to continue if the pool version takes about 100 seconds and the other about 1 second, and you can explain what limits each.

## Virtual threads (Java 21+)

**Virtual threads** (Project Loom) are threads implemented by the JVM: millions can exist; each is a small heap-allocated stack chunk. They run on a small pool of **carrier** OS threads (a ForkJoinPool with as many carriers as cores). When a virtual thread blocks on I/O, a lock, `sleep` or a `BlockingQueue`, the JVM **unmounts** it (saves its stack to the heap) and the carrier runs another virtual thread.

```java
try (var executor = Executors.newVirtualThreadPerTaskExecutor()) {
    for (int i = 0; i < 100_000; i++) {
        int id = i;
        executor.submit(() -> {
            var resp = httpClient.send(request(id), BodyHandlers.ofString());   // plain blocking call
            save(resp.body());
            return null;
        });
    }
}   // waits for all
```

Effects: thread-per-request code with blocking JDBC, HTTP and file calls scales to tens of thousands of concurrent requests without reactive frameworks. Spring Boot (`spring.threads.virtual.enabled=true`), Helidon Nima, Quarkus and Tomcat/Jetty support them.

Caveats:

- **Pinning**: before Java 24, blocking inside `synchronized` blocks (or native frames) **pinned** the virtual thread to its carrier, so a few pinned blockers could starve all carriers. Java 24 (JEP 491) removed pinning for `synchronized`; on Java 21, prefer `ReentrantLock` around blocking calls, and detect pinning with `-Djdk.tracePinnedThreads` or JFR `jdk.VirtualThreadPinned` events.
- **Do not pool virtual threads**; create one per task. Limit concurrency to scarce resources with **semaphores** (e.g., database connections) — a million virtual threads can still overwhelm a 50-connection database pool.
- CPU-bound work gains nothing: there are still only as many carriers as cores.
- `ThreadLocal` per virtual thread can multiply memory; **scoped values** (JEP 506, final in Java 25) are the replacement for request context.

## Goroutines and the Go scheduler

Goroutines start with a **2 KB stack** that grows and shrinks by copying, so millions are practical. The runtime scheduler multiplexes goroutines (G) onto OS threads (M) via logical processors (P, count = `GOMAXPROCS`, default = available CPUs; since Go 1.25 it respects container CPU limits):

- Each P has a local run queue (256 slots) plus a global queue; idle Ps **steal** half of another P's queue.
- Network I/O goes through the **netpoller** (epoll/kqueue): a goroutine blocked on a socket is parked without blocking its thread.
- Blocking system calls (file I/O, cgo) hand the P to another thread so other goroutines continue.
- Goroutines are **preempted** asynchronously (signals, since Go 1.14), so tight loops cannot starve others.

### Channels and CSP

Go follows **CSP** (communicating sequential processes, Hoare 1978): "Do not communicate by sharing memory; share memory by communicating."

```go
func pipeline(ctx context.Context, urls []string) <-chan Result {
    jobs := make(chan string)
    results := make(chan Result, 100)              // buffered: bounded backpressure
    var wg sync.WaitGroup
    for w := 0; w < 16; w++ {                      // worker pool of 16 goroutines
        wg.Add(1)
        go func() {
            defer wg.Done()
            for u := range jobs {                  // ends when jobs is closed
                select {
                case results <- fetch(ctx, u):
                case <-ctx.Done():
                    return
                }
            }
        }()
    }
    go func() {
        defer close(jobs)
        for _, u := range urls {
            select {
            case jobs <- u:
            case <-ctx.Done():
                return
            }
        }
    }()
    go func() { wg.Wait(); close(results) }()      // close results when all workers finish
    return results
}
```

Channel semantics to know:

| Operation | Unbuffered | Buffered (cap n) | Nil channel | Closed channel |
|---|---|---|---|---|
| Send | Blocks until a receiver takes it (synchronization point) | Blocks when full | Blocks forever | **Panics** |
| Receive | Blocks until a sender sends | Blocks when empty | Blocks forever | Returns zero value immediately (`v, ok := <-ch` gives ok = false) |
| Close | — | — | Panics | Panics (double close) |

Rule: only the **sender** closes a channel, and only when no more sends will happen.

### Goroutine leaks

A goroutine blocked forever on a channel nobody will read, or a select without a `ctx.Done()` case, is never collected:

```go
func first(ctx context.Context, urls []string) string {
    ch := make(chan string)                 // unbuffered
    for _, u := range urls {
        go func(u string) { ch <- fetch(u) }(u)   // after the first result, the others block forever → leak
    }
    return <-ch
}
// Fix: make(chan string, len(urls)) so senders never block, and pass ctx to cancel the remaining fetches
```

Detect with `runtime.NumGoroutine()` metrics, `/debug/pprof/goroutine` profiles, and `go.uber.org/goleak` in tests.

## Actors

In the **actor model** (Hewitt, 1973), an actor has private state and a **mailbox**; it processes one message at a time, can send messages, create actors and change its behaviour. No shared memory, no locks.

### Erlang/Elixir (BEAM)

BEAM processes are extremely lightweight (~2.6 KB initial memory), preemptively scheduled by reduction counts, with **per-process garbage collection** (no global GC pauses). Millions run on one node; WhatsApp served about 2 million connections per server on Erlang (2012) and Discord runs its real-time messaging on Elixir.

```elixir
defmodule Counter do
  use GenServer
  def start_link(_), do: GenServer.start_link(__MODULE__, 0, name: __MODULE__)
  def increment, do: GenServer.cast(__MODULE__, :inc)
  def value, do: GenServer.call(__MODULE__, :get)

  @impl true
  def init(n), do: {:ok, n}
  @impl true
  def handle_cast(:inc, n), do: {:noreply, n + 1}      # one message at a time: no races on n
  @impl true
  def handle_call(:get, _from, n), do: {:reply, n, n}
end
```

**"Let it crash"** and **supervision trees**: instead of defensive code for every error, processes crash on unexpected conditions and **supervisors** restart them in a known-good state according to strategies (`one_for_one`, `one_for_all`, `rest_for_one`) with restart intensity limits. Faults stay isolated to the crashed process. This design, with hot code upgrades, gave Ericsson's AXD301 switch its famous availability record.

### Actors on the JVM and elsewhere

Akka (now under the BSL license; the Apache-licensed fork is **Apache Pekko**), Microsoft **Orleans** (virtual actors — "grains" — activated on demand and placed automatically across a cluster; used for Halo's online services), Proto.Actor, Ray actors in Python (Book 31), and Dapr actors.

Actor pitfalls: unbounded mailboxes (backpressure again), request–response between actors that deadlocks (A waits for B while B waits for A), and ordering assumptions across different senders (only per-sender ordering is usually guaranteed).

## Comparing models

| Model | Unit of concurrency | Communication | Blocking cost | Failure isolation |
|---|---|---|---|---|
| OS threads + locks | Thread (MBs, µs switches) | Shared memory | High | None (one thread's corruption affects all) |
| Async/await | Task (state machine, bytes–KBs) | Shared memory, channels | Must not block | None |
| Virtual threads | Virtual thread (KBs) | Shared memory | Low | None |
| Goroutines + channels | Goroutine (2 KB+) | Channels and shared memory | Low | Panics kill the process unless recovered |
| Actors (BEAM) | Process (~2.6 KB) | Messages only (copied) | Low | **Per process**, supervised restarts |

## What comes next

Concurrency handles many waiting tasks; parallelism makes computation faster using many cores. Chapter 6 covers speedup laws, overheads, work stealing and data-parallel programming.

!!! summary "Chapter summary"
    - OS threads are expensive to block; thread pools need bounded queues, correct sizing (cores for CPU, Little's law for I/O), bulkheads per dependency and care with nested waits.
    - Java virtual threads make blocking code scale: don't pool them, limit scarce resources with semaphores, watch pinning on Java 21–23, prefer scoped values.
    - Goroutines are cheap, scheduled M:N with work stealing and a netpoller; channels implement CSP; know channel semantics, close from the sender, and prevent goroutine leaks with contexts and buffers.
    - Actors own state and process messages sequentially; BEAM adds per-process GC, preemption, supervision trees and "let it crash"; Orleans and Pekko bring actors to .NET and the JVM.
    - Choose the model by blocking cost, communication style and failure isolation needs.

!!! exercise "Exercises"
    1. Create a fixed thread pool with an unbounded queue, submit tasks faster than it processes them, and observe memory and latency; switch to a bounded queue with `CallerRunsPolicy`.
    2. Run 100,000 concurrent blocking HTTP calls (to a local slow server) with platform threads and with virtual threads in Java 21+; compare memory and completion time.
    3. Write the goroutine-leak example, detect it with `goleak` in a test, and fix it with a buffered channel and context cancellation.
    4. Build a small Elixir supervision tree with a worker that crashes on bad input; observe restarts and the restart intensity limit.
    5. Implement a bank account as an actor (Erlang/Elixir, Pekko, or a goroutine owning state with a channel) and compare it with a mutex-based implementation under concurrent load.

!!! quiz "Quiz"
    1. How do you size a thread pool for CPU-bound work and for I/O-bound work?
    2. What is pinning with virtual threads, and why does it matter?
    3. What happens when a Go program sends on an unbuffered channel that nobody receives from?
    4. What makes the actor model resilient to failures in Erlang?
    5. Why must a thread pool's queue be bounded in a server?
