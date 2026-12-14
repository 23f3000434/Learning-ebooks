# I/O Models: Blocking, Non-Blocking, epoll, io_uring and the Event Loop

## Where we are

Chapter 5 covered files. This chapter covers how programs wait for I/O, which decides how many concurrent connections a server can handle: blocking I/O with a thread per connection, readiness notification (`select`, `poll`, `epoll`), the event loop built on them (the one in Node from Book 05, Chapter 1), `io_uring` for asynchronous I/O, zero-copy techniques, how language runtimes compare, and how to diagnose I/O-bound services.

Ideas this chapter uses:

- **Blocking call**: a system call that puts the thread to sleep until data is ready.
- **Non-blocking file descriptor**: one where calls return immediately with `EAGAIN` instead of sleeping.
- **Event loop**: a loop that waits for events and runs callbacks (Book 01, Chapter 6; Book 05, Chapter 1).

## The problem

A server must handle 50,000 open connections, most of them idle at any moment. With one thread per connection that is 50,000 threads. Nginx handles it with a handful of processes; Node.js with one thread; Go with goroutines; Java with virtual threads or Netty. All of them rely on the same kernel facilities for waiting on many I/O sources at once. Understanding those facilities explains event loops, async/await, "don't block the event loop", and the performance differences between I/O frameworks.

## First principle: most I/O time is waiting; the question is who waits, and how many waiters one thread can manage

A network read has two phases:

1. **Waiting for data** to arrive (milliseconds to minutes).
2. **Copying data** from the kernel's socket buffer into the application's buffer (microseconds).

I/O models differ in how each phase is handled.

| Model | Waiting | Copying | One thread handles |
|---|---|---|---|
| Blocking I/O | Thread sleeps in `read()` | In `read()` | One connection |
| Non-blocking I/O | `read()` returns `EAGAIN` immediately; program retries | In `read()` | Many, but busy-polling wastes CPU |
| I/O multiplexing (`select`, `poll`, `epoll`, `kqueue`) | Thread sleeps in one call waiting on **many** FDs | Then `read()` on the ready ones | Thousands to millions |
| Signal-driven I/O | Kernel sends `SIGIO` | In `read()` | Rarely used |
| Asynchronous I/O (`io_uring`, Windows IOCP, POSIX AIO) | Kernel performs the whole operation and reports completion | Done by kernel | Many, with fewer system calls |

## Blocking I/O and thread per connection

```c
for (;;) {
    int client = accept(listener, NULL, NULL);       /* blocks until a connection */
    spawn_thread(handle, client);                    /* handle() blocks in read/write */
}
```

Simple and correct; each request's code reads top to bottom. It is the model of classic Java servlet containers, Apache's worker MPM and Ruby/Python WSGI servers with thread pools. Cost: a thread per concurrent connection (Chapter 2). Fine for hundreds to a few thousand connections; strained at tens of thousands, especially with many idle keep-alive or WebSocket connections.

## Readiness: select, poll, epoll

### select and poll

`select()` (1983) and `poll()` take a list of FDs and block until at least one is ready. Problems at scale: the whole list is passed to the kernel **on every call**, and the kernel scans all of them — O(n) per wait. With 10,000 connections and only 10 active, the server does 10,000 units of work to find 10.

### epoll (Linux)

`epoll` keeps the **interest set inside the kernel** and returns only ready FDs:

```c
int ep = epoll_create1(EPOLL_CLOEXEC);

struct epoll_event ev = { .events = EPOLLIN, .data.fd = listener };
epoll_ctl(ep, EPOLL_CTL_ADD, listener, &ev);        /* register once */

struct epoll_event ready[256];
for (;;) {
    int n = epoll_wait(ep, ready, 256, -1);         /* sleeps until something is ready */
    for (int i = 0; i < n; i++) {
        int fd = ready[i].data.fd;
        if (fd == listener) {
            int c;
            while ((c = accept4(listener, NULL, NULL, SOCK_NONBLOCK | SOCK_CLOEXEC)) >= 0) {
                struct epoll_event cev = { .events = EPOLLIN | EPOLLRDHUP, .data.fd = c };
                epoll_ctl(ep, EPOLL_CTL_ADD, c, &cev);
            }
        } else {
            handle_readable(fd);                    /* read until EAGAIN, process, write */
        }
    }
}
```

Cost per `epoll_wait` is proportional to the number of **ready** FDs, not registered ones. This is the foundation of Nginx, Redis, HAProxy, Node.js (libuv), Netty, Go's netpoller, Tokio (via `mio`), Python `asyncio` (`selectors`), and Java NIO on Linux. BSD and macOS have the equivalent **kqueue**; Windows uses **IOCP** (a completion model).

### Level-triggered versus edge-triggered

| Mode | Notifies when | Programming rule |
|---|---|---|
| Level-triggered (default) | **Whenever** the FD is readable | Can read partially; you will be told again |
| Edge-triggered (`EPOLLET`) | Only when the state **changes** (new data arrives) | Must read until `EAGAIN`, or you may never be notified again |

Edge-triggered mode reduces repeated notifications but turns a missed "read until EAGAIN" into a hung connection. Multithreaded servers sharing one epoll instance use `EPOLLONESHOT` or `EPOLLEXCLUSIVE` to avoid several threads waking for the same event (the **thundering herd**).

### Accept scaling

With several worker processes accepting on one port, either they share one listening socket (all wake on a new connection) or each opens its own with **`SO_REUSEPORT`**, and the kernel load-balances new connections across them by hash. Nginx (`reuseport` option), Envoy and many Go/Rust servers use `SO_REUSEPORT` to scale `accept` across cores.

!!! challenge "Checkpoint: a minimal event loop"
    Write a TCP echo server in Python using `selectors` (which uses epoll or kqueue) handling many clients in one thread, then connect 1,000 clients with a script. You are ready to continue if one thread serves all clients and you can explain what the kernel tells your loop on each wake-up.

## The event loop

An **event loop** is a program structured around readiness notification:

```text
loop:
    timeout = time until the nearest timer
    events = epoll_wait(timeout)
    for each ready FD: run its callback (read, parse, maybe write)
    run expired timers
    run queued tasks (promise callbacks, etc.)
```

Node.js's loop (libuv) runs phases: timers → pending callbacks → poll (epoll wait and I/O callbacks) → check (`setImmediate`) → close callbacks, with promise microtasks drained between callbacks (Book 01, Chapter 6).

The central rule: **a callback must never block**, because while it runs, no other connection on that loop progresses. Blocking operations include:

- CPU-heavy work (JSON parsing of huge payloads, regex catastrophes, image processing, bcrypt) — move to worker threads or separate services (Book 07).
- Synchronous file I/O (`fs.readFileSync`).
- Synchronous DNS (`getaddrinfo` blocks; libuv runs it on its thread pool).

### Why the thread pool exists

Readiness APIs work for sockets and pipes, but **regular files are always "ready"** in `epoll` — reading a file can still block on disk. Before `io_uring`, there was no good general asynchronous file API on Linux, so runtimes use **thread pools** for file I/O and other blocking calls: libuv's pool (default **4 threads**, `UV_THREADPOOL_SIZE`), Tokio's `spawn_blocking`, Java's dedicated executors. Saturating a 4-thread pool with slow file reads or DNS lookups is a classic Node.js latency problem.

## io_uring: asynchronous I/O for everything

`io_uring` (Linux 5.1+, 2019) uses two **ring buffers shared between the application and the kernel**:

```text
application                                   kernel
  write SQEs (submission queue entries) ──► submission ring ──► performs read/write/accept/send/...
  read CQEs (completion queue entries)  ◄── completion ring ◄── posts results
```

- Many operations can be submitted with **one** `io_uring_enter` system call — or **zero** with kernel-side polling (`SQPOLL`).
- It supports files (truly asynchronous, including buffered I/O), sockets, `accept`, `connect`, `openat`, `statx`, `fsync`, timeouts, and linked chains of operations.
- Registered buffers and files avoid repeated setup costs; multishot accept/receive handles many events per submission.

```c
/* with liburing: read a file asynchronously */
struct io_uring ring;
io_uring_queue_init(256, &ring, 0);

struct io_uring_sqe *sqe = io_uring_get_sqe(&ring);
io_uring_prep_read(sqe, fd, buf, 4096, 0);         /* read 4 KB at offset 0 */
io_uring_sqe_set_data(sqe, request_ctx);
io_uring_submit(&ring);                             /* one syscall for any number of SQEs */

struct io_uring_cqe *cqe;
io_uring_wait_cqe(&ring, &cqe);
/* cqe->res = bytes read or -errno; cqe->user_data identifies the request */
io_uring_cqe_seen(&ring, cqe);
```

Adoption: high-performance storage engines (ScyllaDB/Seastar, TigerBeetle), PostgreSQL 18 (asynchronous I/O for reads, with `io_method = io_uring` as an option), QEMU, RocksDB (MultiRead), `fio`, Tokio's `tokio-uring`, Java's experimental projects. Caveats: a large and fast-moving kernel attack surface — several container platforms and Android disable it through seccomp, and Google restricted it on production servers — so check whether your environment allows it.

## Copies, buffers and zero-copy networking

Each `read`/`write` on a socket copies between user memory and kernel socket buffers. Ways to reduce cost:

| Technique | What it avoids |
|---|---|
| Larger reads/writes, `writev` (scatter/gather) | System calls per byte |
| `sendfile`, `splice` | Copy through user space for file → socket |
| `MSG_ZEROCOPY`, io_uring zero-copy send | Copy of large user buffers into the kernel (pins pages instead) |
| Kernel TLS (kTLS) | User-space encryption copy; enables `sendfile` with TLS |
| Kernel bypass (DPDK), AF_XDP | The kernel network stack entirely (packet processing in user space) |

Socket buffer sizes (`net.core.rmem_max`, `net.ipv4.tcp_rmem`) and TCP behaviour are covered in Book 19.

## Language runtimes compared

| Runtime | Underneath | You write |
|---|---|---|
| Node.js | libuv: epoll/kqueue/IOCP + thread pool | Callbacks, promises, async/await |
| Python asyncio | `selectors` (epoll) or uvloop (libuv) | async/await; one thread per loop |
| Go | netpoller (epoll) integrated into the goroutine scheduler | Plain blocking-style code; goroutines park on I/O |
| Java | NIO Selector (epoll), Netty; virtual threads park on I/O using the same poller | Callbacks/reactive (Netty, WebFlux) or blocking style on virtual threads |
| Rust | `mio` (epoll/kqueue) under Tokio; io_uring options | async/await with an explicit runtime |
| .NET | IOCP on Windows, epoll on Linux | async/await |
| Nginx, HAProxy, Envoy, Redis | Hand-written event loops on epoll | C/C++ |

The trend is clear: **write blocking-style code, run it on lightweight tasks multiplexed over epoll/io_uring** (Go, virtual threads, async/await). The OS mechanism underneath is the same.

## How to diagnose I/O-bound services

| Symptom | Check |
|---|---|
| Event loop lag (Node `perf_hooks.monitorEventLoopDelay`) | CPU work or sync calls inside callbacks |
| Many threads in `epoll_wait` but slow responses | Downstream latency, connection pool limits |
| High system CPU | Too many small reads/writes; check `strace -c`, batch writes |
| `EMFILE` | FD limits (Chapter 1) |
| Slow file I/O in an async runtime | Thread pool saturation |
| Connection backlog drops | `listen()` backlog and `net.core.somaxconn`; `ss -ltn` shows `Recv-Q` (Book 19) |

## What comes next

Programs also need to communicate with each other and respond to events from the OS, such as a request to shut down. Chapter 7 covers signals, inter-process communication and graceful shutdown.

!!! summary "Chapter summary"
    - I/O = waiting + copying. Blocking I/O dedicates a thread per connection; multiplexing lets one thread wait on many.
    - `select`/`poll` are O(n) per call; `epoll` (and kqueue/IOCP) scale with ready events and underpin every modern server and runtime.
    - Edge-triggered epoll requires reading until EAGAIN; `SO_REUSEPORT` scales accepting across processes.
    - Event loops must never block; file I/O and DNS go to thread pools because files are always "ready".
    - io_uring provides batched, truly asynchronous I/O for files and sockets via shared rings, with security caveats.
    - Zero-copy techniques (`sendfile`, kTLS, `MSG_ZEROCOPY`) and batching reduce per-byte cost.

!!! exercise "Exercises"
    1. Write an epoll-based echo server in C (or use Python's `selectors`) and test it with 10,000 connections using a load tool. Compare with a thread-per-connection version.
    2. In Node.js, block the event loop with a 200 ms synchronous loop on every 10th request; measure the latency impact on the other requests.
    3. Saturate Node's thread pool with `fs.readFile` on many files and `crypto.pbkdf2`, measure latency, then raise `UV_THREADPOOL_SIZE`.
    4. Use `strace -f -c` on Nginx under load; identify the epoll and I/O system calls and their counts.
    5. Run `fio` with `--ioengine=psync`, `libaio` and `io_uring` at queue depth 32; compare IOPS and CPU usage.

!!! quiz "Quiz"
    1. Why does `epoll` scale better than `select` for 50,000 connections?
    2. In Node.js, file reads use a thread pool while sockets use epoll. Why the difference?
    3. What does `sendfile` avoid when serving a static file?
    4. A Go service and a Node service both handle 10,000 connections. How do their models differ?
    5. A service's CPU is 10% but latency is high. How do you check whether it is waiting on I/O?
