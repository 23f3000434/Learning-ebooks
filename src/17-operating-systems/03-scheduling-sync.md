# CPU Scheduling, Synchronization and Deadlock

## Where we are

Chapter 2 introduced processes and threads. This chapter covers how the kernel shares the CPU among them (scheduling policies, Linux's CFS and EEVDF, priorities, CPU limits), how threads coordinate safely through shared memory (mutexes, condition variables, semaphores, read-write locks, lock-free techniques), and deadlock. It builds on the atomic instructions and memory ordering of Book 16, Chapter 5.

Ideas this chapter uses:

- **Critical section**: code that accesses shared data and must not run in two threads at once.
- **Atomic compare-and-swap**: the hardware instruction locks are built on (Book 16, Chapter 5).
- **Runnable vs blocked**: a thread ready to use the CPU versus one waiting for an event.

## The problem

A latency-sensitive API shares a host with a batch job, and its p99 latency doubles. A Kubernetes pod with a CPU limit of 1 core shows only 40% average CPU usage but its requests stall in 50–100 ms bursts. A Java service freezes completely because two threads each hold a lock the other needs. These are scheduling and synchronization problems — the kernel's and your program's.

## Part 1: CPU scheduling

### First principle: many runnable tasks, few CPUs — the scheduler decides who runs, where, and for how long

Goals conflict: **throughput** (finish the most work), **latency/responsiveness** (interactive tasks run promptly), **fairness** (no task starves), and **efficiency** (keep caches warm, save power).

### Classic algorithms (and why each exists)

| Algorithm | Rule | Problem it solves / creates |
|---|---|---|
| First-come, first-served | Run in arrival order until done | Simple; one long job blocks short ones ("convoy effect") |
| Shortest job first | Run the shortest next | Optimal average wait; needs to know lengths; starves long jobs |
| Round robin | Each task gets a time slice (quantum), then goes to the back | Fair, responsive; quantum too small = switch overhead, too large = FCFS |
| Priority scheduling | Highest priority runs | Starvation of low priority; fixed by aging |
| Multi-level feedback queue | Tasks move between queues based on behaviour (I/O-bound tasks rise) | Approximates SJF without knowing lengths; used by classic Unix, Windows, macOS |
| Proportional share / fair queuing | Each task gets CPU in proportion to its weight | Basis of Linux CFS/EEVDF |

### The Linux scheduler: CFS and EEVDF

From 2007 to 2023 Linux used the **Completely Fair Scheduler (CFS)**. Since kernel 6.6 (late 2023) the default is **EEVDF** (Earliest Eligible Virtual Deadline First), which keeps CFS's fairness model and improves latency decisions.

Core ideas:

- Each task has a **virtual runtime** (vruntime): actual CPU time weighted by its priority. The scheduler always prefers tasks that have received less than their fair share.
- **Nice values** (−20 highest priority to +19 lowest) map to weights; each nice step is about a 10% CPU share difference. `nice -n 10 ./batch-job` or `renice +10 -p PID`.
- EEVDF also gives each task a **virtual deadline** based on its requested time slice, so short, latency-sensitive tasks can be picked sooner without breaking fairness.
- There is one run queue **per CPU**; a load balancer migrates tasks between CPUs periodically and when CPUs go idle, considering cache and NUMA topology (Book 16).

Other scheduling classes in Linux:

| Class | Policy | Use |
|---|---|---|
| Real-time | `SCHED_FIFO`, `SCHED_RR` (priorities 1–99, always run before normal tasks) | Audio, industrial control, some low-latency trading (`chrt -f 50 ./app`) |
| Deadline | `SCHED_DEADLINE` (runtime/period/deadline reservations) | Hard periodic workloads |
| Normal | `SCHED_OTHER` (EEVDF) | Everything else |
| Batch / idle | `SCHED_BATCH`, `SCHED_IDLE` | Background jobs that should yield to everything |
| `sched_ext` (6.12+) | Schedulers written as eBPF programs | Experimentation, workload-specific schedulers (used at Meta, Google) |

A runaway `SCHED_FIFO` task can lock up a CPU; the kernel reserves 5% of CPU for normal tasks by default (`sched_rt_runtime_us`) to prevent total lockup.

### Affinity and isolation

```text
$ taskset -c 2,3 ./latency-critical-app        # only run on CPUs 2 and 3
$ taskset -p 4211                              # show affinity of PID 4211
pid 4211's current affinity mask: ff
```

For extreme latency needs, administrators **isolate** CPUs from the general scheduler (`isolcpus=`, `nohz_full=` kernel parameters, or cgroup cpusets) and pin specific threads there. Kubernetes' **static CPU manager policy** gives Guaranteed pods exclusive cores.

### Run queue latency

The time a runnable task waits before getting a CPU is **scheduler latency**. It is invisible in CPU utilization graphs but directly adds to request latency. Measure it:

```text
$ sudo runqlat-bpfcc 10 1          # BCC tool: histogram of run queue wait
     usecs               : count     distribution
         0 -> 1          : 2113     |****                                    |
         2 -> 3          : 18240    |****************************************|
         4 -> 7          : 9871     |*********************                   |
       ...
      2048 -> 4095       : 412      |                                        |
      8192 -> 16383      : 97       |                                        |
```

Also visible per task as the second field of `/proc/PID/schedstat` (time spent waiting on a run queue), and as `PSI` (pressure stall information):

```text
$ cat /proc/pressure/cpu
some avg10=12.40 avg60=9.81 avg300=7.02 total=18234567890
```

`some avg10=12.40` means that in the last 10 seconds, at least one task was waiting for CPU 12.4% of the time. PSI exists for CPU, memory and I/O and is the most direct "are we resource-starved?" signal (systemd-oomd and Kubernetes use it).

### CPU limits in containers: CFS bandwidth throttling

A Kubernetes CPU **limit** is implemented with the cgroup **CPU bandwidth controller**: a container gets a **quota** of CPU time per **period** (default 100 ms). A limit of 1 CPU = 100 ms of CPU time per 100 ms period, **summed across all its threads**.

A multithreaded service with 8 busy threads on an 8-core node uses its 100 ms quota in 12.5 ms of wall time, then is **throttled** — none of its threads may run for the remaining 87.5 ms of the period. Average CPU usage looks low (the limit is never exceeded on average), but requests caught in the throttled window take ~90 ms longer.

```text
$ cat /sys/fs/cgroup/cpu.stat            # cgroup v2, inside the container's cgroup
usage_usec 912345678
nr_periods 45120
nr_throttled 8811                        # 19.5% of periods were throttled
throttled_usec 401234567
```

Remedies:

- Set CPU **requests** for scheduling and avoid tight **limits** for latency-sensitive services (a common recommendation), or set limits well above typical peak.
- Size thread pools to the CPU limit, not the node's core count. Runtimes now read cgroup limits: the JVM (`ActiveProcessorCount`), Go 1.25+ (`GOMAXPROCS` defaults to the cgroup limit; earlier, use `automaxprocs`), .NET, and Node's libuv pool must be set manually (`UV_THREADPOOL_SIZE`).
- Monitor `nr_throttled`/`throttled_usec` (exported by cAdvisor as `container_cpu_cfs_throttled_periods_total`).

## Part 2: Synchronization

### First principle: when threads share mutable data, every access must be ordered by synchronization, or results are undefined

Book 16 Chapter 5 explained the hardware side (coherence, memory ordering, atomics). Here is what the OS and runtimes build on top.

### The race condition

```java
class Counter {
    private int count = 0;
    void increment() { count++; }   // read, add, write: three steps, not atomic
}
```

Two threads each calling `increment()` 1,000,000 times typically end with a total well below 2,000,000. Both read the same value, both add 1, both write — one update is lost.

The code between acquiring and releasing protection is the **critical section**. Correct synchronization needs **mutual exclusion** (one thread at a time in the critical section), **progress** (if no one is inside, someone waiting gets in), and ideally **bounded waiting** (no starvation).

### Primitives

| Primitive | What it does | Use |
|---|---|---|
| **Mutex** (lock) | One holder at a time | Protect shared data |
| **Read-write lock** | Many readers or one writer | Read-mostly data (but RW locks are slower than mutexes when critical sections are short) |
| **Spinlock** | Busy-wait instead of sleeping | Kernel and very short critical sections where sleeping costs more than waiting |
| **Condition variable** | Wait until a condition becomes true; always used with a mutex and a `while` loop | Producer–consumer queues |
| **Semaphore** | Counter with wait (decrement, block at 0) and post (increment) | Limit concurrency (e.g., max 10 DB connections) |
| **Barrier** | All threads wait until N arrive | Phased parallel algorithms |
| **Atomic variables** | Lock-free single-variable operations | Counters, flags, lock-free structures |
| **Channels / message passing** | Transfer data instead of sharing it | Go channels, Rust `mpsc`, actors |

A bounded producer–consumer queue with a mutex and two condition variables:

```c
pthread_mutex_t mu = PTHREAD_MUTEX_INITIALIZER;
pthread_cond_t not_empty = PTHREAD_COND_INITIALIZER, not_full = PTHREAD_COND_INITIALIZER;
int buf[CAP], head = 0, tail = 0, count = 0;

void put(int v) {
    pthread_mutex_lock(&mu);
    while (count == CAP)                       /* while, not if: spurious wakeups and races */
        pthread_cond_wait(&not_full, &mu);     /* atomically releases mu and sleeps */
    buf[tail] = v; tail = (tail + 1) % CAP; count++;
    pthread_cond_signal(&not_empty);
    pthread_mutex_unlock(&mu);
}

int take(void) {
    pthread_mutex_lock(&mu);
    while (count == 0)
        pthread_cond_wait(&not_empty, &mu);
    int v = buf[head]; head = (head + 1) % CAP; count--;
    pthread_cond_signal(&not_full);
    pthread_mutex_unlock(&mu);
    return v;
}
```

The `while` loop matters: a thread can wake up without the condition being true (spurious wakeups are allowed by POSIX, and another thread may have taken the item first).

### futex: how Linux locks sleep

A **futex** ("fast user-space mutex") is an integer in user memory plus a kernel wait queue keyed by its address:

- Uncontended lock/unlock: one atomic instruction in user space — **no system call**.
- Contended: the thread calls `futex(addr, FUTEX_WAIT, expected)` to sleep; the unlocker calls `futex(addr, FUTEX_WAKE, 1)`.

glibc's `pthread_mutex`, Java's `LockSupport.park`, Go's runtime, and Rust's `std::sync::Mutex` all sit on futexes on Linux. `strace -f -e futex` on a contended program shows the sleeping and waking.

### Priority inversion

A low-priority task holds a lock needed by a high-priority task, and a medium-priority task preempts the low-priority one — so the high-priority task waits indefinitely. This froze the Mars Pathfinder lander repeatedly in 1997 until engineers enabled **priority inheritance** on the mutex remotely. Linux supports priority-inheriting futexes (`PTHREAD_PRIO_INHERIT`), used by real-time systems.

!!! challenge "Checkpoint: create and fix a deadlock"
    Write two threads that each lock mutex A and B in opposite orders with a short sleep between, so the program hangs. Capture the thread stacks (`jstack`, `gdb thread apply all bt`, or `py-spy dump`). You are ready to continue if the stacks show each thread waiting for the other's lock, and a global lock order fixes it.

## Part 3: Deadlock

### The four conditions

A deadlock — a set of threads each waiting forever for a resource held by another — requires **all four** (Coffman conditions):

1. **Mutual exclusion**: resources cannot be shared.
2. **Hold and wait**: a thread holds one resource while waiting for another.
3. **No preemption**: resources cannot be forcibly taken.
4. **Circular wait**: a cycle of threads each waiting on the next.

Breaking any one prevents deadlock. The practical tool is breaking **circular wait** with a **global lock order**:

```java
// Deadlock-prone: thread 1 transfers A→B (locks A then B), thread 2 transfers B→A (locks B then A)
void transfer(Account from, Account to, long amount) {
    synchronized (from) {
        synchronized (to) { from.debit(amount); to.credit(amount); }
    }
}

// Fixed: always lock in a fixed order (by account id)
void transfer(Account from, Account to, long amount) {
    Account first = from.id() < to.id() ? from : to;
    Account second = first == from ? to : from;
    synchronized (first) {
        synchronized (second) { from.debit(amount); to.credit(amount); }
    }
}
```

The same bug exists in databases: two transactions updating the same rows in opposite orders deadlock; PostgreSQL detects the cycle after `deadlock_timeout` (1 s) and aborts one transaction (`ERROR: deadlock detected`). The same fix applies: update rows in a consistent order (e.g., sorted by primary key).

Other strategies:

| Strategy | How | Trade-off |
|---|---|---|
| Lock ordering | Global order for acquiring locks | Requires discipline across the codebase |
| Try-lock with timeout | `tryLock(100, ms)`, back off and retry | Possible livelock; needs randomized backoff |
| Acquire all at once | Take every needed lock atomically | Reduces concurrency |
| Detection and recovery | Build a wait-for graph, abort a victim | Databases do this; complex in applications |
| Avoid shared locks | Message passing, single-owner data, actors | Different design style |

**Livelock**: threads keep reacting to each other and make no progress (two people stepping aside in the same direction repeatedly). Randomized backoff fixes it. **Starvation**: a thread never gets the resource (unfair locks, readers starving writers).

### Finding deadlocks in practice

| Platform | Tool |
|---|---|
| JVM | `jstack PID` or `jcmd PID Thread.print` — prints "Found one Java-level deadlock" with the cycle |
| Go | Runtime panics `fatal error: all goroutines are asleep - deadlock!` for total deadlocks; `SIGQUIT` dumps all goroutine stacks |
| Native | `gdb -p PID` then `thread apply all bt`; ThreadSanitizer (`-fsanitize=thread`) and Helgrind detect lock-order problems in tests |
| PostgreSQL | `pg_locks` joined with `pg_stat_activity`; server log shows deadlock details |

Lock-order checkers (Linux kernel's `lockdep`, ThreadSanitizer's deadlock detector) find potential cycles in testing even when the deadlock did not occur.

## What comes next

Threads and processes need memory as well as CPU time. Chapter 4 covers virtual memory: how each process gets a private address space, how pages are mapped on demand, and what memory numbers such as RSS actually mean.

!!! summary "Chapter summary"
    - Linux schedules normal tasks with EEVDF (successor to CFS): weighted fair shares by vruntime plus virtual deadlines; real-time, deadline, batch and eBPF (`sched_ext`) classes exist.
    - Run queue latency and PSI reveal CPU starvation that utilization graphs hide.
    - Container CPU limits use CFS bandwidth quotas per 100 ms period; multithreaded services get throttled in bursts. Watch `nr_throttled`, size thread pools to the limit, and be careful with limits for latency-sensitive services.
    - Races lose updates; protect critical sections with mutexes, condition variables (always in a `while` loop), semaphores, atomics or channels. Linux locks are built on futexes.
    - Deadlock needs mutual exclusion, hold-and-wait, no preemption and circular wait; global lock ordering is the standard fix, in code and in database transactions.

!!! exercise "Exercises"
    1. Run a CPU-bound program at nice 0 and nice 19 on the same core (`taskset`); measure each one's share of CPU.
    2. In a container with `--cpus=1`, run a program with 8 busy threads and a latency probe thread. Read `cpu.stat` and plot probe latency. Then raise the limit and compare.
    3. Implement the bounded queue in Java with `ReentrantLock` and two `Condition`s; test with 4 producers and 4 consumers.
    4. Create a deliberate deadlock with two locks in Java; capture it with `jstack`. Fix it with lock ordering.
    5. Reproduce a PostgreSQL deadlock with two `psql` sessions updating two rows in opposite orders; read the server log entry.

!!! quiz "Quiz"
    1. A container has a CPU limit of 0.5 cores and a request takes 100 ms of CPU. Why might its latency be much longer than 200 ms at times?
    2. Why must a condition variable wait be in a `while` loop rather than an `if`?
    3. Name the four conditions for deadlock and which one lock ordering breaks.
    4. What is priority inversion, and how is it addressed?
    5. When is a spinlock better than a sleeping mutex?
