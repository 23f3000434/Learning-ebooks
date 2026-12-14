# Signals, Inter-Process Communication and Graceful Shutdown

## Where we are

Chapter 6 covered I/O. This chapter covers how processes are notified of events and how they communicate: signals (SIGTERM, SIGKILL, SIGINT, SIGCHLD and handlers), graceful shutdown (needed for zero-downtime deploys in Book 08 and Kubernetes in Book 32), and inter-process communication: pipes, Unix sockets, shared memory, and how to choose among them in system design.

Ideas this chapter uses:

- **Signal**: an asynchronous notification sent to a process by the kernel or another process.
- **Graceful shutdown**: stopping new work, finishing in-flight requests and closing resources before exiting (Book 08, Chapter 6).
- **Pipe**: a one-way byte stream between processes, as in `ls | grep x`.

## The problem

Deploys drop requests because processes exit immediately on `SIGTERM`. A service ignores Ctrl+C. A pipeline `producer | consumer` hangs forever. Two processes on the same machine talk over HTTP to `localhost` and spend more time on TCP than on work. These are problems of signals and inter-process communication (IPC).

## Part 1: Signals

### First principle: a signal is an asynchronous notification delivered to a process by the kernel

A signal interrupts whatever the process is doing (between instructions) and runs a handler, applies a default action, or is ignored.

| Signal | Number | Default | Sent by / meaning |
|---|---|---|---|
| `SIGHUP` | 1 | Terminate | Terminal closed; by convention "reload configuration" for daemons (Nginx, HAProxy) |
| `SIGINT` | 2 | Terminate | Ctrl+C |
| `SIGQUIT` | 3 | Core dump | Ctrl+\; JVM prints a thread dump; Go dumps goroutines |
| `SIGKILL` | 9 | Terminate | **Cannot be caught or ignored**; OOM killer, `kill -9`, end of a grace period |
| `SIGSEGV` | 11 | Core dump | Invalid memory access |
| `SIGPIPE` | 13 | Terminate | Writing to a pipe/socket with no reader |
| `SIGTERM` | 15 | Terminate | Polite request to exit (`kill`, systemd stop, Kubernetes pod deletion, `docker stop`) |
| `SIGCHLD` | 17 | Ignore | A child exited/stopped |
| `SIGSTOP` / `SIGCONT` | 19 / 18 | Stop / continue | Cannot catch SIGSTOP; job control |
| `SIGUSR1`, `SIGUSR2` | 10, 12 | Terminate | Application-defined (e.g., reopen logs, toggle debug) |
| `SIGBUS` | 7 | Core dump | Bad memory access to a mapped file (e.g., truncated `mmap`) |

### Handlers must be minimal

A signal can arrive in the middle of `malloc` or `printf`, so a handler may only call **async-signal-safe** functions (`write`, `_exit`, setting a `volatile sig_atomic_t` flag, a few others). Calling `printf` or `malloc` in a handler can deadlock or corrupt memory. The standard pattern: the handler sets a flag or writes a byte to a pipe; the main loop notices and acts. Linux's `signalfd` turns signals into readable events for an event loop, which is what most runtimes do internally.

Two other rules:

- **System calls interrupted by a handled signal** may fail with `EINTR`; retry them (or use `SA_RESTART`).
- **`SIGPIPE`** kills a process that writes to a closed socket unless ignored. Servers ignore it (`signal(SIGPIPE, SIG_IGN)`) and handle `EPIPE` errors instead; most language runtimes do this for you.

### Graceful shutdown: the most common signal work you will do

When Kubernetes deletes a pod (rolling deploy, scale-down, node drain):

```text
1. Pod marked Terminating; it is removed from Service endpoints (asynchronously — load balancers take seconds to notice).
2. preStop hook runs (if defined).
3. SIGTERM sent to PID 1 of each container.
4. Wait terminationGracePeriodSeconds (default 30 s).
5. SIGKILL anything still running.
```

A correct service, on `SIGTERM`:

1. Optionally keeps serving for a few seconds (or uses a `preStop` sleep) so load balancers stop sending new traffic — otherwise requests arriving in that window get connection refused.
2. Stops accepting new connections and fails readiness checks.
3. Finishes in-flight requests (with a deadline shorter than the grace period).
4. Stops consumers from taking new jobs; finishes or returns in-progress jobs to the queue.
5. Flushes logs, metrics and buffers; closes database pools.
6. Exits with code 0.

```typescript
// Node.js HTTP server graceful shutdown
const server = app.listen(3000);
let shuttingDown = false;

process.on("SIGTERM", () => {
  shuttingDown = true;                                  // readiness endpoint starts returning 503
  setTimeout(() => {
    server.close(async () => {                          // stop accepting; wait for open requests
      await db.end();
      process.exit(0);
    });
    server.closeIdleConnections();                      // keep-alive sockets with no request
    setTimeout(() => process.exit(1), 20_000).unref();  // hard deadline below the 30 s grace period
  }, 5_000);                                            // let load balancers notice first
});
```

```go
// Go: http.Server.Shutdown waits for active connections
ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGTERM, os.Interrupt)
defer stop()
go srv.ListenAndServe()
<-ctx.Done()
time.Sleep(5 * time.Second)
shutdownCtx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
defer cancel()
srv.Shutdown(shutdownCtx)
```

Spring Boot (`server.shutdown=graceful`), Gunicorn, Puma and others have built-in equivalents. Reminder from Chapter 2: if your app is PID 1 and has no `SIGTERM` handler, the signal is ignored and the container is killed after the grace period.

!!! challenge "Checkpoint: graceful shutdown"
    Write an HTTP server that handles SIGTERM by stopping new connections, waiting for in-flight requests (up to 20 seconds), then exiting. Start a slow 5-second request, send SIGTERM, and check the request completes. You are ready to continue if the request succeeds and new connections are refused after the signal.

## Part 2: Inter-process communication

### The options

| Mechanism | Shape | Scope | Typical use |
|---|---|---|---|
| **Pipe** (`pipe()`, shell `\|`) | One-way byte stream | Related processes | Shell pipelines, parent ↔ child |
| **Named pipe (FIFO)** | One-way byte stream with a filesystem name | Same machine | Simple producer/consumer |
| **Unix domain socket** | Bidirectional stream or datagram, filesystem path or abstract name | Same machine | Docker API (`/var/run/docker.sock`), PostgreSQL local connections, systemd, sidecars |
| **TCP/UDP socket** | Network streams/datagrams | Any machine | Everything over networks |
| **Shared memory** | Common pages | Same machine | Highest throughput (databases, browsers, trading) |
| **Message queues** (POSIX `mq_*`) | Discrete messages with priorities | Same machine | Rare in modern apps |
| **Signals** | Tiny notifications | Same machine | Control (stop, reload) |
| **eventfd** | 64-bit counter as an FD | Same process/related | Waking event loops |
| **Files and locks** (`flock`, `fcntl`) | Shared files with advisory locks | Same machine (careful on NFS) | Single-instance locks, PID files |
| **D-Bus, Binder** | Structured message buses | Desktop Linux, Android | System services |

### Pipes and backpressure

A pipe has a kernel buffer (64 KB by default on Linux). When it is full, the writer **blocks**; when it is empty, the reader blocks. This gives pipelines natural **backpressure**: `zcat huge.gz | grep ERROR | head -5` stops `zcat` early because `head` exits after five lines, `grep` then gets `SIGPIPE`/`EPIPE`, and so on up the chain.

Classic deadlock: a parent writes a large input to a child's stdin while the child writes a large output to its stdout, and the parent reads stdout only after finishing writing. Both pipe buffers fill; both block forever. Fix: read and write concurrently (threads, an event loop, or your language's `communicate()`/`waitFor` helpers that do this).

### Unix domain sockets versus TCP on localhost

Unix domain sockets skip the TCP/IP stack (no checksums, no congestion control, no port allocation). For small messages they typically achieve **~30–50% lower latency and higher throughput** than TCP over loopback. They also support:

- **Permission control** through file permissions on the socket path.
- **Peer credentials** (`SO_PEERCRED`): the server learns the client's PID/UID/GID — PostgreSQL's `peer` authentication uses this.
- **Passing file descriptors** between processes (`SCM_RIGHTS`) — used by systemd socket activation, zero-downtime proxy upgrades (HAProxy, Envoy hot restart), and container runtimes.

Connecting to PostgreSQL via `host=/var/run/postgresql` instead of `localhost`, or Nginx to an app via `unix:/run/app.sock`, is a free improvement for co-located processes.

### Shared memory and its synchronization

Chapter 4 showed how to map shared memory. Because both processes access the same bytes, they need synchronization: atomics, process-shared mutexes (`PTHREAD_PROCESS_SHARED`), or lock-free ring buffers (single-producer/single-consumer rings are common). Examples: PostgreSQL's shared buffers and lock tables, Chrome's GPU process communication, LMAX-style trading pipelines, and Linux's own io_uring rings (Chapter 6).

### File locks

```bash
# run a cron job only if the previous run finished
flock -n /var/lock/report.lock ./generate-report.sh || echo "already running"
```

`flock` and `fcntl` locks are **advisory**: processes that do not check them are not stopped. They are released when the process exits (even on crash), which makes them better than PID files for single-instance guarantees. On network file systems, lock semantics vary — prefer a database or coordination service (etcd, ZooKeeper — Book 22) for distributed locks.

## Part 3: Choosing IPC in system design

| Situation | Choose |
|---|---|
| Processes on different machines | Network protocols (HTTP, gRPC, message brokers) |
| Sidecar or agent on the same host | Unix domain socket (gRPC and HTTP both run over UDS) |
| Very high throughput between co-located processes | Shared memory ring buffer |
| Simple batch composition | Pipes and files |
| Process control | Signals (`SIGTERM`, `SIGHUP`) |
| Mutual exclusion on one host | `flock` |
| Coordination across hosts | Database locks or a consensus store |

## What comes next

The last chapter brings the kernel features together: containers are ordinary processes with restricted views, resources and privileges, and virtual machines virtualise the hardware itself. Chapter 8 also shows how Linux boots.

!!! summary "Chapter summary"
    - Signals are asynchronous notifications; SIGKILL and SIGSTOP cannot be caught; handlers must only set flags or use async-signal-safe calls; handle EINTR and ignore SIGPIPE in servers.
    - Graceful shutdown on SIGTERM: delay for load balancer deregistration, stop accepting, drain in-flight work with a deadline below the grace period, close resources, exit 0.
    - Pipes give byte streams with built-in backpressure; avoid the full-buffer deadlock by reading and writing concurrently.
    - Unix domain sockets beat loopback TCP for co-located processes and support peer credentials and FD passing.
    - Shared memory is fastest and needs explicit synchronization; `flock` gives crash-safe single-host locks.

!!! exercise "Exercises"
    1. Write a server that handles SIGTERM gracefully; deploy it to a local Kubernetes cluster and run a load test during a rolling update. Count failed requests with and without the preStop delay.
    2. Reproduce the pipe deadlock with a parent that writes 1 MB to `cat` before reading its output; then fix it.
    3. Benchmark request/response latency for 100-byte messages over TCP loopback and over a Unix domain socket (`socat` or a small program).
    4. Use `flock` to ensure a cron job never runs twice concurrently; kill it with `kill -9` and show the lock is released.
    5. Send `SIGQUIT` to a running JVM and a running Go program; read the dumps and identify what each thread/goroutine is doing.

!!! quiz "Quiz"
    1. Why can SIGKILL not be caught, and what does Kubernetes send before it?
    2. A shell script started as the container's entrypoint does not pass SIGTERM to the app. Why, and how do you fix it?
    3. Why is it unsafe to call `printf` or allocate memory inside a signal handler?
    4. When is shared memory better than a Unix socket for IPC, and what does it require?
    5. Why does a pipeline `producer | consumer` slow the producer when the consumer is slow?
