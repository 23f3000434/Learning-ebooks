# Event Loops and Async/Await Across Languages

## Where we are

Chapter 3 finished the thread-based tools. This chapter covers the other model: async code, which runs many tasks on few threads by suspending a task whenever it would wait. It covers why async exists, how event loops work (Node from Book 05, Chapter 1, built on epoll from Book 17, Chapter 6), function colouring, structured concurrency, cancellation and how Python asyncio, Rust's Tokio, C# and JavaScript compare.

Ideas this chapter uses:

- **Event loop**: a loop that waits for ready events and runs their callbacks (Book 17, Chapter 6).
- **Promise or future**: a value that will be available later (Book 01, Chapter 6).
- **Cooperative scheduling**: tasks give up the thread only at suspension points (`await`).

## The problem

A Node.js API handles 10,000 concurrent connections on one thread — until one request parses a 50 MB JSON body and every other request waits 800 ms. A Python service using `asyncio` calls a synchronous database driver and its throughput drops to one request at a time. A Rust Tokio service deadlocks because a task holds a `std::sync::Mutex` across an `.await`. Async programming gives massive concurrency with few threads, but only if you understand what actually runs where.

## First principle: async code runs many tasks on few threads by suspending a task whenever it would wait for I/O and resuming it when the I/O is ready — so a task that does not suspend blocks everyone sharing its thread

## Why async exists

A thread per connection costs memory (a stack of 1–8 MB reserved; tens of KB actually touched), kernel scheduling, and context switches (~1–5 µs). At 10,000+ mostly idle connections (WebSockets, long polling, slow clients), threads become expensive. Event loops use the kernel's readiness APIs (**epoll**, **kqueue**, **IOCP**, **io_uring** — Book 17, Chapter 6) to watch thousands of sockets from one thread and run a small callback or task step when one is ready.

## The event loop

```text
loop forever:
    run all ready tasks/callbacks until each one waits (awaits I/O, a timer, or yields)
    compute the time until the next timer
    block in epoll_wait / kqueue for I/O events (or until that timer)
    mark tasks whose I/O or timers are ready as runnable
```

### Node.js

Node.js runs JavaScript on **one main thread** with the **libuv** event loop. Loop phases: timers → pending callbacks → poll (I/O) → check (`setImmediate`) → close callbacks. Between each callback, Node drains the **microtask queue** (resolved promises, `queueMicrotask`) and `process.nextTick` queue.

```javascript
setTimeout(() => console.log("timeout"), 0);
setImmediate(() => console.log("immediate"));
Promise.resolve().then(() => console.log("microtask"));
process.nextTick(() => console.log("nextTick"));
console.log("sync");
// sync, nextTick, microtask, then timeout/immediate (order between these two varies at top level)
```

File system operations, DNS lookups via `getaddrinfo`, some crypto and zlib run on libuv's **thread pool** (4 threads by default, `UV_THREADPOOL_SIZE`); network I/O uses epoll/kqueue directly. A service doing many concurrent `fs` or `dns.lookup` calls can be limited by those 4 threads.

**Blocking the event loop** is the central Node.js failure mode: CPU-heavy work (big `JSON.parse`, synchronous crypto, regex backtracking, image processing, large loops) stops every other request. Measure with `perf_hooks.monitorEventLoopDelay()` (event-loop lag); fix by streaming parsers, chunking work with `setImmediate`, moving CPU work to **worker threads** (`worker_threads`) or separate services.

### Python asyncio

```python
import asyncio, httpx

async def fetch_all(urls):
    async with httpx.AsyncClient(timeout=5) as client:
        async with asyncio.TaskGroup() as tg:                      # Python 3.11+ structured concurrency
            tasks = [tg.create_task(client.get(u)) for u in urls]
        return [t.result().status_code for t in tasks]

asyncio.run(fetch_all([f"https://example.com/?q={i}" for i in range(100)]))
```

Pitfalls:

- Calling **blocking** functions inside coroutines (`requests.get`, `time.sleep`, synchronous DB drivers, CPU-heavy work) blocks the whole loop. Use async libraries (httpx, asyncpg, aiokafka), or offload with `await asyncio.to_thread(blocking_fn)` / a process pool for CPU work.
- Forgetting `await` creates a coroutine that never runs (Python warns "coroutine was never awaited").
- Tasks created with `asyncio.create_task` and not referenced can be garbage-collected mid-flight; keep references or use `TaskGroup`.
- Enable debug mode (`PYTHONASYNCIODEBUG=1`) to log callbacks that take longer than 100 ms.

### Rust async with Tokio

Rust `async fn` compiles to a **state machine** (a `Future`) with no heap allocation per await; an executor polls futures when their wakers signal readiness. **Tokio** is the dominant runtime: a multi-threaded work-stealing scheduler with an I/O driver (epoll/kqueue) and timers.

```rust
#[tokio::main]
async fn main() -> anyhow::Result<()> {
    let listener = tokio::net::TcpListener::bind("0.0.0.0:8080").await?;
    loop {
        let (mut socket, _) = listener.accept().await?;
        tokio::spawn(async move {                       // lightweight task, not an OS thread
            let mut buf = [0u8; 4096];
            loop {
                let n = match socket.read(&mut buf).await { Ok(0) | Err(_) => return, Ok(n) => n };
                if socket.write_all(&buf[..n]).await.is_err() { return; }
            }
        });
    }
}
```

(`read`/`write_all` come from `tokio::io::{AsyncReadExt, AsyncWriteExt}`.)

Rules:

- Do not block in async code: use `tokio::task::spawn_blocking` for blocking or CPU-heavy work; Tokio warns nothing by default, so use `tokio-console` to see tasks that poll too long.
- Do not hold a `std::sync::Mutex` guard across `.await` (the task may suspend while holding it, blocking other tasks or deadlocking); use `tokio::sync::Mutex` when a lock must span awaits, or restructure to release before awaiting.
- **Cancellation** = dropping the future: any `.await` point can be the last thing that runs. Code must be **cancel-safe** (e.g., partial reads into a buffer that is lost on drop); `tokio::select!` documents which operations are cancel-safe.

### C#, Kotlin, Java and others

- **C#** popularized async/await (2012); `Task`-based, with a thread pool and synchronization contexts. "Sync over async" (`.Result`, `.Wait()`) can deadlock UI and old ASP.NET contexts and starves the thread pool.
- **Kotlin coroutines**: suspending functions, structured concurrency via `CoroutineScope`, dispatchers (`Dispatchers.IO`, `Default`).
- **Java**: `CompletableFuture` chains; since Java 21, **virtual threads** make blocking code cheap instead (Chapter 5), reducing the need for async APIs.
- **Go** has no async/await: goroutines are cheap enough that blocking style is used everywhere (Chapter 5).

!!! challenge "Checkpoint: block the loop on purpose"
    In Python asyncio (or Node), run 100 concurrent tasks that each `await asyncio.sleep(1)`, and time it. Then add one task that calls `time.sleep(3)` (or a CPU loop). You are ready to continue if the first run takes about 1 second, the second about 4 seconds, and you can explain why and fix it with `asyncio.to_thread` or a worker.

## Function colouring

In languages with async/await, async functions can only be awaited from async functions; sync functions cannot easily call them (and async code must not call blocking functions). This splits libraries into two "colours" — async and sync versions of HTTP clients, database drivers, file APIs. Go, Erlang/Elixir and Java virtual threads avoid colouring by making blocking cheap.

## Structured concurrency

Unstructured `spawn` creates tasks whose lifetimes are not tied to their creator: errors get lost, tasks leak after the request is done, cancellation does not propagate. **Structured concurrency** requires child tasks to complete (or be cancelled) before their parent scope exits:

| Language | Construct |
|---|---|
| Python | `asyncio.TaskGroup` (3.11+), Trio nurseries |
| Kotlin | `coroutineScope { }`, `supervisorScope` |
| Swift | `async let`, `withTaskGroup` |
| Java | `StructuredTaskScope` (preview in Java 21–25, under continued development) |
| Rust | `tokio::task::JoinSet`; scoped tasks with `FuturesUnordered` patterns |
| Go | `errgroup.Group` with `context` |

```go
// Go: fetch user, orders and recommendations concurrently; cancel the rest on first error
g, ctx := errgroup.WithContext(r.Context())
var user User; var orders []Order; var recs []Product
g.Go(func() (err error) { user, err = users.Get(ctx, id); return })
g.Go(func() (err error) { orders, err = ordersSvc.List(ctx, id); return })
g.Go(func() (err error) { recs, err = recsSvc.For(ctx, id); return })
if err := g.Wait(); err != nil { return err }       // ctx is cancelled for the others when one fails
```

## Cancellation and timeouts

Every concurrent operation needs a way to stop: client disconnected, deadline exceeded, sibling failed.

- Go: `context.Context` passed through every call; check `ctx.Done()`; libraries honour it.
- JavaScript: `AbortController` / `AbortSignal` (`fetch(url, { signal: AbortSignal.timeout(2000) })`).
- Python: `asyncio.timeout(2)` (3.11+), task cancellation raises `CancelledError` (do not swallow it).
- Rust: dropping futures; `tokio::time::timeout`.
- Java/C#: `CancellationToken`, interrupts, `Future.cancel`.

Propagate deadlines downstream (Book 06): a request with 300 ms left should not start a 2-second database query.

## Backpressure

Async makes it easy to start unbounded work: `Promise.all(tenThousandRequests)` opens 10,000 connections at once; reading from a fast socket into an unbounded in-memory queue exhausts memory. Bound concurrency explicitly:

```javascript
import pLimit from "p-limit";
const limit = pLimit(20);                                      // at most 20 in flight
const results = await Promise.all(urls.map((u) => limit(() => fetch(u))));
```

Streams with backpressure (Node.js streams' `highWaterMark` and `pipeline()`, Reactive Streams in Java, Rust's bounded `mpsc` channels, Go buffered channels) slow producers down when consumers lag. Unbounded queues anywhere in a pipeline eventually become the outage.

## Choosing a concurrency style for a service

| Workload | Good fit |
|---|---|
| Many concurrent connections, I/O-bound (APIs, proxies, chat) | Event loop / async (Node.js, Tokio, asyncio), goroutines, virtual threads |
| CPU-bound request processing | Thread pools sized to cores; separate workers; avoid blocking the loop |
| Mixed | Async for I/O + bounded pools for CPU work (`spawn_blocking`, worker threads, process pools) |
| Simple internal tools | Plain threads or sync code — simplicity wins |

## What comes next

Async avoids the cost of blocked OS threads with special syntax. Other runtimes make blocked tasks cheap instead. Chapter 5 covers thread pools, virtual threads, goroutines, channels and actors.

!!! summary "Chapter summary"
    - Async runs many tasks on few threads by suspending at I/O; event loops wait on epoll/kqueue/IOCP/io_uring and run ready tasks.
    - Node.js: single-threaded JS with libuv phases, microtasks and a 4-thread pool for fs/DNS/crypto; never block the event loop — measure loop lag, use worker threads.
    - Python asyncio: avoid blocking calls, keep task references, use TaskGroup; offload with to_thread or processes.
    - Rust: futures are state machines polled by executors like Tokio; don't block, don't hold std mutexes across awaits, design for cancel safety.
    - Function colouring splits ecosystems; goroutines and virtual threads avoid it.
    - Structured concurrency ties task lifetimes to scopes; propagate cancellation and deadlines; bound concurrency and apply backpressure everywhere.

!!! exercise "Exercises"
    1. Write a Node.js server with one endpoint that does a 500 ms CPU loop and another that returns immediately; load both and measure latency of the fast endpoint; fix with `worker_threads`.
    2. In Python, call `requests.get` inside 50 asyncio tasks and measure total time; then switch to httpx async and to `asyncio.to_thread`.
    3. Hold a `std::sync::Mutex` guard across an `.await` in Tokio (the compiler may reject it for `Send` reasons in spawned tasks); explain the error and restructure the code.
    4. Implement concurrent fan-out with `errgroup` in Go and show that a failing call cancels the others via the context.
    5. Process a 5 GB file line by line with Node.js streams and `pipeline()` without exceeding 100 MB of memory.

!!! quiz "Quiz"
    1. What is function colouring, and why does it spread through a codebase?
    2. Why can an un-awaited promise or task lose errors?
    3. What does structured concurrency guarantee?
    4. How should cancellation work in async code, and what goes wrong without it?
    5. Why do async Rust futures do nothing until polled, while JavaScript promises start immediately?
