# Virtual Memory, Paging and Memory Allocation

## Where we are

Chapter 3 covered sharing the CPU. This chapter covers sharing memory: virtual memory gives each process a private address space, which the kernel and the MMU map to physical memory page by page, on demand. It covers page tables, the layout of a process, page faults, reading memory numbers (VSZ, RSS, PSS), memory-mapped files, swapping, overcommit and the OOM killer, and how allocators such as `malloc` work. It extends the TLB material in Book 16, Chapter 4.

Ideas this chapter uses:

- **Page**: the unit of memory mapping, usually 4 KB (Book 16, Chapter 4).
- **MMU and TLB**: hardware that translates virtual to physical addresses, and its translation cache (Book 16, Chapter 4).
- **Heap and stack**: regions for dynamically allocated data and for function-call frames (Book 00, Chapter 3).

## The problem

`top` says a Java process uses 12 GB of "VIRT" memory on a machine with 8 GB of RAM. A container is OOM-killed although the application's heap is only half its limit. A Go service's memory never goes down after a traffic spike. A server becomes unresponsive while still having "free" memory. To read memory numbers correctly and fix these problems, you need to know how virtual memory works.

## First principle: every process sees its own private address space; the kernel and the MMU map it to physical memory page by page, on demand

Programs never use physical addresses. Every load and store uses a **virtual address**, which the CPU's **memory management unit (MMU)** translates using **page tables** set up by the kernel (Book 16, Chapter 4 covered the TLB that caches these translations).

This gives:

1. **Isolation**: process A cannot even name process B's memory.
2. **Simplicity**: every program can assume the same layout (code at a fixed region, a large contiguous heap).
3. **Overcommitment and laziness**: memory is promised now and provided only when touched.
4. **Sharing**: the same physical page (libc code, a file in the page cache) can appear in many processes.
5. **Tricks**: copy-on-write, memory-mapped files, swapping, guard pages.

## Pages and page tables

Memory is divided into **pages**, usually 4 KB (16 KB on Apple Silicon; huge pages of 2 MB and 1 GB on x86). A virtual address splits into a page number and an offset:

```text
x86-64, 4-level paging (48-bit virtual addresses):
| 9 bits PML4 | 9 bits PDPT | 9 bits PD | 9 bits PT | 12 bits offset |
   index into each level of the page-table tree       byte in the 4 KB page
```

Each **page table entry (PTE)** holds the physical frame number plus flags:

| Flag | Meaning |
|---|---|
| Present | Page is in RAM; if not, access causes a page fault |
| Writable | Writes allowed (clear for read-only and copy-on-write pages) |
| User | Accessible from user mode |
| NX (no-execute) | Cannot execute code from this page (protects stacks and heaps from injected code) |
| Accessed / Dirty | Set by hardware on access/write; used by the kernel to choose pages to evict and to know what to write back |

A 48-bit address space is 256 TB; 5-level paging (57-bit, 128 PB) exists on newer servers for very large memory machines.

## The address space of a process

```text
$ cat /proc/self/maps            # (abbreviated, x86-64)
55c4a1e00000-55c4a1e02000 r--p 00000000 08:01 1835  /usr/bin/cat     ← ELF headers, read-only data
55c4a1e02000-55c4a1e07000 r-xp 00002000 08:01 1835  /usr/bin/cat     ← code
55c4a1e0b000-55c4a1e0c000 rw-p 0000a000 08:01 1835  /usr/bin/cat     ← data
55c4a2f0e000-55c4a2f2f000 rw-p 00000000 00:00 0     [heap]
7f6c3e200000-7f6c3e228000 r--p 00000000 08:01 2209  /usr/lib/x86_64-linux-gnu/libc.so.6
7f6c3e228000-7f6c3e3bd000 r-xp 00028000 08:01 2209  /usr/lib/x86_64-linux-gnu/libc.so.6
7f6c3e600000-7f6c3e621000 rw-p 00000000 00:00 0                         ← anonymous mmap (malloc arena)
7ffd1c8f1000-7ffd1c912000 rw-p 00000000 00:00 0     [stack]
7ffd1c9b4000-7ffd1c9b6000 r-xp 00000000 00:00 0     [vdso]
```

From low to high: program code and data, the heap (grown with `brk`), memory-mapped files and shared libraries, anonymous mappings (large allocations, thread stacks), and the main thread's stack near the top. Positions are randomized each run (**ASLR**) to make exploits harder. The kernel occupies the upper half of the 64-bit address space, inaccessible from user mode.

## Demand paging and page faults

When a program allocates memory (via `mmap` or `brk`), the kernel only records the **virtual memory area (VMA)**; no physical memory is assigned. The first access to each page causes a **page fault**:

| Fault type | What happened | Cost |
|---|---|---|
| **Minor** | Page is available in RAM (new zero page, page cache hit, COW copy) — just needs a PTE | ~0.1–1 µs |
| **Major** | Data must be read from disk (file-backed page not cached, or swapped out) | ~100 µs (NVMe) to ~10 ms (HDD) |
| **Invalid** | Address not in any VMA, or permission violation | `SIGSEGV` — the program crashes |

```text
$ /usr/bin/time -v python3 -c "x = bytearray(500_000_000)"
	Maximum resident set size (kbytes): 497680
	Major (requiring I/O) page faults: 0
	Minor (reclaiming a frame) page faults: 122312
```

Allocating and zeroing 500 MB caused ~122,000 minor faults (one per 4 KB page). `perf stat -e page-faults,major-faults` and `sar -B` show fault rates; a high **major** fault rate on a server means it is reading from disk (or swap) to run — a performance emergency.

## Reading memory numbers correctly

| Number | Meaning | Where |
|---|---|---|
| **VSZ / VIRT** | Total virtual address space reserved | `ps`, `top` — mostly meaningless for capacity (a JVM reserves large ranges it never touches) |
| **RSS / RES** | Physical pages currently mapped into the process (includes shared pages like libc) | `ps`, `top` |
| **PSS** | RSS with shared pages divided among sharers | `/proc/PID/smaps_rollup`, `smem` — best for "how much does this process cost?" |
| **USS** | Pages only this process uses | `smem` |
| Anonymous vs file-backed | Heap/stack (must go to swap to free) vs mapped files (can be dropped and re-read) | `/proc/PID/smaps` (`Anonymous:`) |
| cgroup memory usage | What the container limit counts: anonymous memory + **page cache charged to the cgroup** + kernel memory | `/sys/fs/cgroup/memory.current`, `memory.stat` |

System-wide view:

```text
$ free -h
               total        used        free      shared  buff/cache   available
Mem:            31Gi        9.8Gi       1.2Gi       412Mi        20Gi        20Gi
Swap:          2.0Gi          0B       2.0Gi
```

"Free" is 1.2 GB but **"available" is 20 GB**: Linux uses otherwise idle RAM for the **page cache** (Chapter 5) and gives it back instantly when programs need it. Low "free" memory is normal and healthy; low "available" memory is the real warning. (This is the "Linux ate my RAM" confusion.)

## Memory-mapped files

`mmap` maps a file into the address space so reads and writes become memory accesses served from the page cache:

```c
int fd = open("data.bin", O_RDONLY);
struct stat st; fstat(fd, &st);
const char *p = mmap(NULL, st.st_size, PROT_READ, MAP_PRIVATE, fd, 0);
/* p[0] ... p[st.st_size-1] are the file's bytes; pages load on first touch */
```

Used by: the dynamic loader (shared libraries), LMDB and early MongoDB (MMAPv1), Lucene/Elasticsearch index files, Kafka index files, SQLite (optionally), Prometheus TSDB, and tools that process large files.

Trade-offs:

- Simple random access to large files and zero-copy sharing between processes.
- But I/O errors arrive as `SIGBUS` instead of an error code; the kernel, not the application, decides what to cache and when to write back; and page faults on a cold mapping stall the thread unpredictably. That is why many databases (PostgreSQL, InnoDB, RocksDB by default) manage their own buffer pool with explicit I/O instead — a debated design choice ("Are You Sure You Want to Use MMAP in Your Database Management System?", CIDR 2022).

## Swapping and memory pressure

When RAM runs low, the kernel **reclaims** pages:

1. Clean page-cache pages are dropped (they can be re-read from files).
2. Dirty page-cache pages are written back first, then dropped.
3. Anonymous pages are written to **swap** (if configured), and become major faults when touched again.

Reclaim is managed with LRU-like lists (active/inactive; since 6.1, the **multi-generational LRU** on many distributions). `vm.swappiness` (0–200, default 60) biases reclaim between file pages and anonymous pages.

Symptoms of memory pressure:

```text
$ vmstat 1
 r  b   swpd   free   buff  cache   si   so    bi    bo   in   cs us sy id wa
 2  6 812344  98120   1204  91236 4120 8811  22310  9120 ...      12 31 18 39
```

`si`/`so` (swap in/out per second) non-zero continuously, high `bi` (blocks read), high `wa` (I/O wait) and tasks in `b` (D state): the machine is **thrashing** — spending its time moving pages instead of doing work. Latency becomes terrible long before anything crashes. `cat /proc/pressure/memory` quantifies it.

Many production setups disable swap for latency-critical services (Kubernetes historically required it off; it now supports swap in limited modes) and rely on memory limits plus fast OOM handling; others use a small swap or **zram** (compressed RAM swap) to absorb rarely used pages. Either way, the real fix is right-sizing memory.

!!! challenge "Checkpoint: watch demand paging"
    Write a program that allocates 1 GB with `malloc` (or a large `bytearray` in Python without touching it), prints its RSS from `/proc/self/status`, then writes one byte per 4 KB page and prints RSS again. You are ready to continue if RSS grows only after writing, and you can explain why using page faults.

## Overcommit and the OOM killer

Linux, by default (`vm.overcommit_memory = 0`), allows processes to allocate more virtual memory than RAM + swap, betting they will not touch it all. When physical memory truly runs out and reclaim fails, the **OOM killer** picks a process (largest memory weighted by `oom_score_adj`) and sends `SIGKILL`.

```text
$ dmesg -T | grep -i -A5 "out of memory"
[Thu Dec 11 10:42:03 2026] Out of memory: Killed process 4211 (java) total-vm:14021320kB,
    anon-rss:7801224kB, file-rss:0kB, shmem-rss:0kB, UID:1000 pgtables:16232kB oom_score_adj:0
```

In containers, the **cgroup** memory limit triggers a cgroup-local OOM kill (exit code 137, Kubernetes reason `OOMKilled`). Important details:

- The limit counts **page cache** charged to the container too. A container that writes large files can approach its limit through cache; the kernel reclaims that cache first, so it usually does not cause OOM, but it does cause reclaim latency.
- Runtimes must be configured for the limit: the JVM uses container-aware defaults (`-XX:MaxRAMPercentage`, default 25% of the limit for heap) but also needs non-heap memory (metaspace, thread stacks, code cache, direct buffers, GC structures). A JVM with `-Xmx` equal to the container limit **will** be OOM-killed eventually.
- Node.js: `--max-old-space-size`; Go: `GOMEMLIMIT` (soft limit that makes the GC work harder near the limit).
- cgroup v2 offers `memory.high` (throttle and reclaim aggressively) below `memory.max` (OOM kill). userspace OOM daemons (`systemd-oomd`, Facebook's `oomd`) kill based on PSI earlier and more predictably.

## How memory allocators work

`malloc`/`free` (and `new`/`delete`, and language runtimes underneath their GC) manage memory **inside** the process; they request big chunks from the kernel with `brk`/`mmap` and hand out small pieces.

Design problems an allocator solves:

- **Speed**: allocation must cost tens of nanoseconds.
- **Fragmentation**: freed holes that are too small to reuse waste memory.
- **Concurrency**: many threads allocating without contending on one lock.
- **Returning memory** to the OS.

Common designs:

| Allocator | Key ideas | Used by |
|---|---|---|
| **glibc malloc (ptmalloc2)** | Per-thread **arenas** (up to 8 × cores), bins of free chunks by size, `mmap` for large (≥128 KB by default) allocations | Default on most Linux distributions |
| **jemalloc** | Size classes, per-thread caches, many arenas, good fragmentation behaviour, detailed stats | FreeBSD, Redis (default build), Rust (formerly), many services |
| **tcmalloc** | Per-thread/per-CPU caches, central free lists, huge-page aware (newer versions) | Google services, many C++ servers |
| **mimalloc** | Free-list sharding per page, very fast | Microsoft projects, some runtimes |

A real and common production problem: **glibc malloc fragmentation with many threads**. Each thread may use a different arena; memory freed in one arena cannot be reused by another and is rarely returned to the OS. A Java/Ruby/Python service using native libraries can show RSS growing to several times its "live" memory. Fixes: `MALLOC_ARENA_MAX=2`, or switching to jemalloc/tcmalloc with `LD_PRELOAD` — both widely documented fixes (Ruby on Rails, Kafka connectors, Elasticsearch native memory).

### Garbage-collected runtimes and the OS

GC runtimes allocate memory from the OS in large regions and manage them internally:

- They often **do not return** freed heap to the OS immediately (to avoid repeated faults), so RSS stays high after a spike. JVM G1 and ZGC uncommit memory after idle periods (`-XX:G1PeriodicGCInterval`, ZGC's `ZUncommitDelay`); Go returns memory to the OS in the background (scavenger), visible with `GODEBUG=madvdontneed=1` behaviour differences.
- Runtimes use `madvise(MADV_DONTNEED / MADV_FREE)` to tell the kernel pages can be reclaimed without unmapping them. With `MADV_FREE`, RSS stays high until the kernel actually needs memory — confusing graphs, not a leak.

Book 26 covers JVM memory in depth; Book 24 covers manual memory management.

## Shared memory

Processes can share memory explicitly:

- `mmap` with `MAP_SHARED` on a file, or on an anonymous region before `fork`.
- POSIX shared memory (`shm_open` → `/dev/shm`) — used by PostgreSQL for its shared buffer pool (with `mmap`), by Chrome between processes, by high-frequency trading systems.
- `memfd_create` for anonymous shareable memory passed via file descriptors.

Shared memory is the fastest IPC (no copying) but requires synchronization (atomics or process-shared mutexes) — Chapter 7.

## Common mistakes

| Mistake | Better |
|---|---|
| Alerting on low "free" memory | Alert on low "available" memory and memory PSI |
| Judging process size by VIRT | Use RSS/PSS and runtime-specific metrics (heap, off-heap) |
| JVM `-Xmx` equal to container limit | Leave 25–50% headroom for non-heap memory, or use `MaxRAMPercentage` |
| Treating slowly rising RSS as a leak without checking | Check allocator fragmentation, `MADV_FREE`, page cache in cgroup, GC uncommit behaviour |
| Ignoring major page faults | They mean disk I/O on the critical path |
| Running latency-critical services with heavy swapping | Size memory; limit with cgroups; avoid thrashing |

## What comes next

Memory holds data while programs run; files hold it permanently. Chapter 5 covers file systems, the page cache that sits between them and memory, and how to make writes durable correctly.

!!! summary "Chapter summary"
    - Virtual memory gives each process a private address space translated by page tables and the MMU; PTE flags enforce permissions and track access.
    - Memory is allocated lazily: page faults (minor and major) populate pages on first touch; invalid accesses cause SIGSEGV.
    - Read memory correctly: RSS/PSS not VIRT; "available" not "free"; cgroup usage includes page cache.
    - `mmap` maps files into memory; convenient but with I/O-error and control trade-offs for databases.
    - Under pressure, Linux reclaims cache, then swaps; thrashing destroys latency; PSI measures pressure.
    - Overcommit plus the OOM killer (or cgroup limits) decide who dies; configure runtime heaps below container limits.
    - Allocators (glibc, jemalloc, tcmalloc, mimalloc) trade speed, fragmentation and concurrency; arena fragmentation is a common RSS-growth cause.

!!! exercise "Exercises"
    1. Write a program that `mmap`s 10 GB of anonymous memory but touches only 100 MB. Compare VIRT and RSS in `top` and in `/proc/PID/status`.
    2. Use `/usr/bin/time -v` to count minor and major faults when reading a 2 GB file twice (cold cache, then warm). Clear the cache between runs with `echo 3 > /proc/sys/vm/drop_caches` (root).
    3. Run a JVM in a container with a 512 MB limit and `-Xmx512m`; generate load until it is OOM-killed. Then set `-XX:MaxRAMPercentage=60` and repeat.
    4. Run a multithreaded C program that allocates and frees random sizes; compare RSS under glibc, `MALLOC_ARENA_MAX=2`, and jemalloc via `LD_PRELOAD`.
    5. Read `/proc/pressure/memory` while a program allocates memory until the system starts swapping. Describe what happens to `some` and `full`.

!!! quiz "Quiz"
    1. A process shows VSZ 12 GB and RSS 400 MB. Is it using 12 GB of RAM?
    2. Why do ten processes sharing a library not use ten times its memory?
    3. What is a minor versus major page fault?
    4. A JVM in a container with a 2 GB limit is killed although its heap is set to 2 GB. Why?
    5. Why can freeing memory in a program not reduce its RSS?
