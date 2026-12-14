# Processes and Threads

## Where we are

Chapter 1 described the kernel boundary. This chapter covers what the kernel runs: processes, each with its own address space and resources, and threads, which share an address space. It covers the process lifecycle (`fork`, `exec`, `wait`, zombies), threads, the cost of context switches, sessions and daemons, and how to choose between processes, threads and event loops for a service.

Ideas this chapter uses:

- **Address space**: the set of memory addresses a process can use, private to it (Chapter 4 covers how).
- **PID**: the process identifier.
- **Context switch**: the kernel saving one thread's CPU state and loading another's.

## The problem

Production systems are collections of processes and threads: a PostgreSQL server forks one process per connection; Nginx runs a few worker processes with event loops; a Java service runs hundreds of threads; Node.js runs one main thread plus a thread pool; Go runs thousands of goroutines on a few OS threads. Each model has different costs, failure modes and limits. To choose and debug them you need to know what processes and threads actually are to the kernel.

## First principle: a process is an address space plus resources; a thread is a stream of execution inside it

- A **process** owns: a virtual address space (Chapter 4), a file descriptor table, credentials (user, group, capabilities), signal handlers, a current directory, resource limits, and one or more threads.
- A **thread** owns: registers (including program counter and stack pointer), a stack, a signal mask, thread-local storage, and a scheduling state. Threads in the same process **share** memory and file descriptors.

In Linux both are **tasks** (`struct task_struct`). A thread is a task that shares its address space and FD table with other tasks; the `clone()` system call decides what is shared:

```text
fork()                → clone(SIGCHLD)                                   new address space (copy), new FD table (copy)
pthread_create()      → clone(CLONE_VM | CLONE_FS | CLONE_FILES | CLONE_SIGHAND | CLONE_THREAD | ...)   shares everything
container processes   → clone(CLONE_NEWPID | CLONE_NEWNS | CLONE_NEWNET | ...)                         new namespaces (Chapter 8)
```

`ps` shows processes; `ps -eLf` or `top -H` show threads. Each thread has its own ID (TID); the process ID (PID) is the TID of the first thread (the thread group leader).

```text
$ ps -o pid,nlwp,rss,cmd -C java
    PID NLWP   RSS CMD
   4211  187 1843220 java -Xmx2g -jar orders.jar
```

`NLWP` (number of lightweight processes) = 187 threads.

## Process lifecycle

```text
          fork/clone
              │
              ▼
          ┌────────┐   scheduled    ┌─────────┐
          │ Ready  │ ─────────────► │ Running │
          │  (R)   │ ◄───────────── │  (R)    │
          └────────┘   preempted    └────┬────┘
              ▲                          │ waits for I/O, lock, sleep
              │ event happens            ▼
              │                   ┌──────────────────────┐
              └────────────────── │ Sleeping (S) or      │
                                  │ Uninterruptible (D)  │
                                  └──────────────────────┘
                     exit │
                          ▼
                    ┌───────────┐  parent calls wait()   gone
                    │ Zombie (Z)│ ───────────────────►
                    └───────────┘
```

| State (ps STAT) | Meaning | What it tells you |
|---|---|---|
| `R` | Running or runnable (waiting for a CPU) | Many `R` tasks > CPUs = CPU saturation |
| `S` | Interruptible sleep (waiting for an event; signals wake it) | Normal for idle servers |
| `D` | **Uninterruptible sleep** (waiting for I/O inside the kernel; cannot be killed until it returns) | Disk or NFS problems; contributes to load average |
| `Z` | Zombie: exited, waiting for parent to read exit status | Parent bug if they accumulate |
| `T` | Stopped (SIGSTOP, debugger) | |
| `I` | Idle kernel thread | |

**Load average** (`uptime`, `/proc/loadavg`) on Linux counts tasks in `R` **and** `D` states, averaged over 1, 5 and 15 minutes. A load of 40 on a 16-core machine might mean CPU saturation, or 30 tasks stuck in `D` waiting on a slow disk. Check with `vmstat 1` (`r` = runnable, `b` = blocked in D) before concluding.

### fork, exec and copy-on-write

`fork()` creates a child that is a copy of the parent. Copying gigabytes of memory would be slow, so the kernel uses **copy-on-write (COW)**: parent and child share the same physical pages, marked read-only; the first write to a page triggers a fault, and only that page is copied.

```c
#include <stdio.h>
#include <unistd.h>
#include <sys/wait.h>

int main(void) {
    int x = 1;
    pid_t pid = fork();
    if (pid == 0) {                 /* child */
        x = 2;                      /* COW: child gets its own copy of this page */
        execlp("echo", "echo", "hello from child", (char *)NULL);
        _exit(127);                 /* only reached if exec failed */
    }
    int status;
    waitpid(pid, &status, 0);       /* reap the child: avoids a zombie */
    printf("parent: x=%d, child exit=%d\n", x, WEXITSTATUS(status));
}
```

Real-world consequences:

- **Redis** snapshots (`BGSAVE`) fork the server; the child writes the dataset to disk while the parent keeps serving. Memory usage can grow up to 2× in the worst case as the parent modifies pages (each modified page is copied). That is why Redis advises leaving memory headroom and why Linux's `vm.overcommit_memory=1` is recommended for it.
- **PostgreSQL** forks a backend process per connection: strong isolation (a crash in one backend does not corrupt others' private memory) but each process costs several MB, so thousands of connections need a pooler such as PgBouncer.
- **Python multiprocessing** with `fork` on Linux shares parent memory cheaply until written — but reference counting writes to every object it touches, so pages get copied anyway ("copy-on-read" in practice). `gc.freeze()` before forking reduces this.
- Forking a process with many threads copies only the calling thread; locks held by other threads stay locked forever in the child. Hence: in multithreaded programs, call only `exec` (or async-signal-safe functions) after `fork`, or use `posix_spawn`.

### Zombies and orphans

When a process exits, the kernel keeps a small entry (PID, exit status, resource usage) until the parent calls `wait`. A parent that never waits accumulates **zombies**; each holds a PID. If the parent dies first, children are **re-parented** to PID 1 (or a designated "subreaper"), which must reap them.

In containers, **your application is often PID 1**. If it spawns subprocesses and does not reap them, zombies accumulate; and PID 1 does not get default signal handling (a `SIGTERM` with no handler is ignored for PID 1), so the container ignores `docker stop` until the 10-second timeout forces `SIGKILL`. Fixes: use a minimal init (`tini`, `docker run --init`, `dumb-init`), or make your program handle `SIGTERM` and reap children.

## Threads

### Why threads

- Use multiple cores within one process with shared memory (no copying between processes).
- Overlap blocking operations (one thread waits for I/O while another computes).

### What threads cost

| Cost | Typical value (Linux, x86-64) |
|---|---|
| Creating and joining a thread | ~10–50 µs |
| Default stack reservation | 8 MB virtual (`ulimit -s`), only touched pages use RAM; Java default 1 MB (`-Xss`) |
| Context switch between threads | ~1–5 µs direct cost, plus cache and TLB pollution that can cost more |
| Kernel limits | `kernel.threads-max`, `kernel.pid_max` (default 4,194,304 on 64-bit), cgroup `pids.max` |

A thread-per-connection server with 10,000 connections needs 10,000 threads: memory for stacks, scheduler overhead, and constant context switching. This is the classic **C10K problem** that led to event loops (Chapter 6) and, more recently, user-space threads.

### Thread models in runtimes

| Model | How it maps | Examples |
|---|---|---|
| **1:1** (kernel threads) | Each language thread is one OS thread | C/C++ `pthread`, Java platform threads, Rust `std::thread`, .NET threads |
| **N:1** (green threads on one OS thread) | Many user-space tasks multiplexed on one OS thread | Node.js event loop with callbacks/promises, Python `asyncio`, early Java |
| **M:N** (user-space scheduler over a pool of OS threads) | Many lightweight tasks on a few OS threads; runtime switches tasks at blocking points | **Go goroutines**, **Java virtual threads** (JDK 21+), Erlang/Elixir processes, Rust Tokio tasks, Kotlin coroutines |

Go's scheduler (G-M-P model) and Java's virtual threads make blocking-style code scale to hundreds of thousands of concurrent tasks: when a task blocks on network I/O, the runtime parks it and runs another task on the same OS thread, using epoll underneath. Each goroutine starts with a ~2–8 KB stack that grows as needed (versus megabytes for an OS thread). Book 23 compares these models in depth.

Pitfalls of M:N runtimes: a task that blocks in a way the runtime cannot intercept (a long CPU loop without yield points in older Go versions, a `synchronized` block around blocking I/O in Java 21–23 which "pins" the carrier thread, a blocking file read, a native call) occupies a whole OS thread.

!!! challenge "Checkpoint: see the lifecycle"
    Write a program that forks a child which exits immediately, while the parent sleeps 30 seconds without calling `wait`. Run `ps -o pid,ppid,stat,cmd` during the sleep. You are ready to continue if you see the child in state `Z` (zombie) and can explain why it remains and what removes it.

## Context switches

A **context switch** saves one task's registers and restores another's. Switching between processes also switches the page-table root (CR3 on x86); with PCID/ASID tags the TLB does not always need flushing, but caches still hold the previous task's data.

```text
$ vmstat 1
procs -----------memory---------- ---swap-- -----io---- -system-- ------cpu-----
 r  b   swpd   free   buff  cache   si   so    bi    bo   in   cs us sy id wa st
 3  0      0 812344  91236 2210456    0    0     0    12 4123 9012 22  6 72  0  0
18  0      0 811900  91236 2210460    0    0     0     8 9840 152311 61 34  5  0  0
```

The second line shows 18 runnable tasks and 152,000 context switches per second with 34% system time — the machine spends a third of its CPU in the kernel switching threads. Per-process counts are in `/proc/PID/status` (`voluntary_ctxt_switches` — the task blocked; `nonvoluntary_ctxt_switches` — it was preempted) and `pidstat -w 1`.

High voluntary switches usually mean lots of blocking (locks, I/O); high non-voluntary switches mean more runnable threads than CPUs. Both point to the same fix: fewer threads doing more work each (thread pools sized to cores, event loops, batching).

## Process relationships, sessions and daemons

- Processes form a **tree** (`pstree -p`). Every process has a parent (PPID).
- **Process groups** and **sessions** organize jobs for terminals: Ctrl+C sends `SIGINT` to the foreground process group; closing a terminal sends `SIGHUP` to the session.
- A traditional **daemon** detached itself with a double fork and `setsid`. Today, **systemd** (or a container runtime, or Kubernetes) supervises services: it starts them, restarts them on failure, collects logs from stdout, and applies resource limits. Write services to run in the foreground and log to stdout (Book 18 covers systemd units).

## Choosing a concurrency structure

| Structure | Strengths | Weaknesses | Examples |
|---|---|---|---|
| Process per request/connection | Strong isolation, simple code | Memory per process, expensive creation, IPC for sharing | Classic CGI, PostgreSQL backends, Apache prefork |
| Pre-forked worker processes | Isolation + reuse; uses all cores | Shared state needs IPC/external store | Nginx workers, Gunicorn, PHP-FPM, Node cluster |
| Thread per request (pool) | Shared memory, simple blocking code | Threads are heavy; contention | Traditional Java servlet containers, Rails Puma |
| Event loop (one thread per core) | Very high concurrency per thread | Must never block; callback/async code | Nginx, Node.js, Redis (mostly single-threaded), Netty |
| M:N lightweight tasks | Blocking-style code at high concurrency | Runtime pitfalls (pinning, blocking calls) | Go, Java virtual threads, Erlang, Tokio |

## What comes next

With many threads ready to run and only a few cores, the kernel must decide who runs next, and threads sharing memory must coordinate. Chapter 3 covers scheduling, synchronisation and deadlock.

!!! summary "Chapter summary"
    - A process is an address space plus resources; threads are execution streams sharing that process's memory and FDs. In Linux both are tasks created by `clone` with different sharing flags.
    - States R, S, D, Z, T explain load average and stuck processes; D-state tasks count toward load and point to I/O problems.
    - `fork` uses copy-on-write; it powers Redis snapshots and PostgreSQL backends and has pitfalls with threads and memory growth.
    - Parents must reap children; PID 1 in containers needs an init or explicit signal handling and reaping.
    - OS threads cost memory and context switches; M:N runtimes (Go, virtual threads, Erlang) multiplex many tasks onto few threads.
    - Measure context switches with `vmstat`, `pidstat -w` and `/proc/PID/status`; too many runnable threads or too much blocking both hurt.

!!! exercise "Exercises"
    1. Write a program that forks 5 children and never waits; find the zombies with `ps`. Fix it with `waitpid`.
    2. Run a container whose entrypoint is a shell script that ignores SIGTERM; time `docker stop`. Then add `--init` or a `trap` and compare.
    3. Create 10,000 OS threads in Java and 100,000 virtual threads that each sleep for 10 seconds. Compare memory (RSS) and creation time.
    4. Use `vmstat 1` and `pidstat -w 1` while running a thread-pool benchmark with 4, 64 and 1,024 threads on a 4-core machine. Explain the context-switch numbers.
    5. Trigger a Redis `BGSAVE` on a large dataset while writing heavily; observe memory usage of the parent and child with `smem` or `/proc/PID/smaps_rollup`.

!!! quiz "Quiz"
    1. After `fork`, the parent and child both have a 2 GB heap. Why does `fork` not copy 2 GB?
    2. What is the difference between a zombie and an orphan process?
    3. Why is a thread switch within the same process cheaper than a switch between processes?
    4. A server creates one thread per connection and handles 20,000 idle connections. What resources does this consume?
    5. Why do container entrypoints often need an init process (such as `tini`) as PID 1?
