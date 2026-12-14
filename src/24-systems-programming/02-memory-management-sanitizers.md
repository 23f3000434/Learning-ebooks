# Manual Memory Management, Allocators and Memory-Safety Bugs

## Where we are

Chapter 1 showed C's view of memory. This chapter covers the heap: stack versus heap, how `malloc` and `free` work (Book 17, Chapter 4 introduced allocators), the memory-safety bugs (leaks, double free, use-after-free, buffer overflow) behind most serious security vulnerabilities, tools that find them (AddressSanitizer, Valgrind, fuzzers), and ownership discipline in C.

Ideas this chapter uses:

- **Ownership**: the one part of the code responsible for freeing an allocation.
- **Buffer overflow**: writing past the end of an allocated region.
- **Sanitizer**: compiler instrumentation that detects bugs at run time.

## The problem

A C service's memory grows by 200 MB per day until the OOM killer restarts it. A use-after-free crash appears once a week with a corrupted stack trace that points nowhere useful. Heartbleed (2014) leaked private keys from a large share of the internet's HTTPS servers through a missing bounds check. Switching from glibc's `malloc` to jemalloc cuts a service's memory by 30%. All of this lives in manual memory management: who allocates, who frees, and what the allocator does in between.

## First principle: every heap allocation has exactly one owner responsible for freeing it exactly once, after the last use — violating any part of that sentence is a leak, a double free or a use-after-free

## Stack versus heap

| | Stack | Heap |
|---|---|---|
| Allocation | Move the stack pointer: ~1 instruction | `malloc`: tens of ns (fast path) to µs (system calls) |
| Lifetime | Until the function returns | Until `free` |
| Size limit | ~8 MB main thread (Linux default), less for other threads | Available memory |
| Failure mode | Stack overflow (deep recursion, huge local arrays) → SIGSEGV | NULL return / OOM kill; fragmentation |

Never return a pointer to a local variable (dangling as soon as the function returns); compilers warn (`-Wreturn-local-addr`).

## How malloc works

`malloc` manages memory obtained from the kernel with `brk`/`sbrk` (growing the heap) and `mmap` (separate regions, used for large allocations — glibc's default threshold is 128 KB, adjusted dynamically).

glibc's **ptmalloc2**:

- Each chunk has a header (size and flags) before the user pointer; a `malloc(24)` uses a 32-byte chunk on 64-bit.
- Freed chunks go into **bins** by size: tcache (per-thread caches of small chunks, fast, no locking), fastbins, small bins, large bins, and an unsorted bin; adjacent free chunks **coalesce**.
- Multiple **arenas** (up to 8 × cores on 64-bit) reduce lock contention between threads — but each arena holds its own free memory, which can inflate memory use in multi-threaded programs (`MALLOC_ARENA_MAX=2` is a common fix for Java and Ruby processes with large RSS).
- Freed memory is not always returned to the OS: it stays in bins for reuse; only the top of the heap is trimmed (`malloc_trim` forces it).

Alternative allocators, used via linking or `LD_PRELOAD`:

| Allocator | Design | Notes |
|---|---|---|
| **jemalloc** | Size classes, per-thread caches, arenas, background purging via `madvise` | FreeBSD default; used by Redis (bundled), Rust (formerly), Meta |
| **tcmalloc** (Google) | Per-CPU caches (restartable sequences), central free lists, huge-page awareness | Google's fleet; reported fleet-wide memory and throughput gains |
| **mimalloc** (Microsoft) | Free-list sharding per page, very fast | Drop-in for many runtimes |
| Arena / bump allocators | Allocate by bumping a pointer; free everything at once | Compilers, request-scoped allocation, games; PostgreSQL's memory contexts work this way |
| Pools / slabs | Fixed-size objects | Kernel slab allocator, network buffers |

**Fragmentation**: after many allocations and frees of mixed sizes, free memory is scattered in pieces too small to reuse, so RSS stays high even though live data is small. Symptoms: RSS grows while the application's own accounting is flat. Fixes: a different allocator (jemalloc/tcmalloc often fragment less), arena allocation for request-scoped data, fewer size variations, and periodic restarts as a last resort.

Inspect allocator behaviour: `malloc_stats()` / `malloc_info()` in glibc, jemalloc's `MALLOC_CONF=stats_print:true`, `/proc/<pid>/smaps_rollup`, and heap profilers (below).

## Memory-safety bugs

| Bug | Example | Consequence |
|---|---|---|
| **Buffer overflow** (stack or heap) | `char buf[16]; strcpy(buf, user_input);` | Overwrites adjacent data or return addresses → code execution |
| **Out-of-bounds read** | Heartbleed: copying `payload_length` bytes from a much shorter buffer | Leaks secrets (keys, passwords, session cookies) |
| **Use-after-free** | Freed object still referenced and later used | Attacker reallocates the memory with controlled data → code execution; the most exploited bug class in browsers |
| **Double free** | `free(p); free(p);` | Corrupts allocator metadata → exploitation |
| **Uninitialized memory** | Reading a `malloc`ed buffer before writing | Leaks old data; nondeterministic behaviour |
| **Memory leak** | Allocation never freed (lost pointer, error paths) | Growing memory, OOM |
| **Integer overflow → small allocation** | `malloc(count * size)` overflows to a small number, then writes `count` items | Heap overflow (use `calloc` or checked multiplication) |
| **Type confusion** | Treating an object as a different type | Memory corruption |

Heartbleed's core, simplified:

```c
/* the request says: "send me back these N bytes" — N came from the attacker */
unsigned int payload_length = read_u16(request);       // up to 65,535
memcpy(response, request_payload, payload_length);     // payload actually 1 byte → reads 64 KB of server memory
/* fix: if (1 + 2 + payload_length + 16 > record_length) discard the request */
```

!!! challenge "Checkpoint: catch bugs with ASan"
    Write three small C bugs (heap buffer overflow by one byte, use-after-free, and a leak), compile with `-fsanitize=address -g`, and run each. You are ready to continue if ASan reports each bug with the allocation and access stack traces, and you can fix all three.

## Finding memory bugs

### Sanitizers (compile-time instrumentation)

```bash
clang -g -O1 -fsanitize=address,undefined -fno-omit-frame-pointer prog.c -o prog && ./prog
```

**AddressSanitizer (ASan)** puts **redzones** around allocations and **quarantines** freed memory, tracking validity in shadow memory (1 shadow byte per 8 application bytes). Overhead ~2× CPU, ~2–3× memory. A use-after-free report:

```text
==31337==ERROR: AddressSanitizer: heap-use-after-free on address 0x602000000010 at pc 0x55... READ of size 4
    #0 0x55... in process_order order.c:42
    #1 0x55... in main main.c:17
0x602000000010 is located 0 bytes inside of 8-byte region freed by thread T0 here:
    #0 0x7f... in free
    #1 0x55... in release_order order.c:30
previously allocated by thread T0 here:
    #0 0x7f... in malloc
    #1 0x55... in new_order order.c:12
```

It gives the access, the free and the allocation stacks — usually enough to fix the bug in minutes.

| Sanitizer | Finds |
|---|---|
| ASan | Out-of-bounds (heap, stack, globals), use-after-free, double free, leaks (LeakSanitizer) |
| UBSan | Signed overflow, invalid shifts, null dereference, misaligned access, bad casts |
| MSan | Uninitialized reads (Clang only; requires instrumented libraries) |
| TSan | Data races (Book 23, Chapter 7) |
| HWASan / MTE | Hardware-assisted tagging (ARM): low overhead, usable in production on Android and ARM servers |

Run sanitizer builds in CI and in fuzzing. Production hardening uses cheaper defences: stack canaries (`-fstack-protector-strong`), `_FORTIFY_SOURCE=3` (bounds-checked libc calls where sizes are known), PIE + ASLR, non-executable stacks, RELRO, control-flow integrity (CFI, Intel CET shadow stacks, ARM PAC/BTI), and hardened allocators (Scudo on Android, GrapheneOS's hardened_malloc).

### Valgrind

`valgrind --leak-check=full ./prog` runs the program on a simulated CPU (20–50× slower) and reports invalid accesses, uninitialized use and leaks without recompiling. Useful for binaries you cannot rebuild.

### Fuzzing

**Fuzzers** generate inputs to exercise code paths, guided by coverage; combined with sanitizers they find memory bugs efficiently.

```c
// fuzz_parser.c — libFuzzer target
#include <stdint.h>
#include <stddef.h>
int parse_message(const uint8_t *data, size_t len);

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
    parse_message(data, size);
    return 0;
}
// clang -g -O1 -fsanitize=fuzzer,address fuzz_parser.c parser.c -o fuzz && ./fuzz corpus/
```

Tools: libFuzzer, AFL++, honggfuzz, `cargo fuzz` (Rust), Go's native fuzzing (`go test -fuzz`), Jazzer (Java). Google's **OSS-Fuzz** has found over 10,000 vulnerabilities and 36,000 bugs across 1,000+ open-source projects. Any code that parses untrusted input (file formats, network protocols, compression, image decoders) should be fuzzed.

### Heap profiling and leak hunting

| Tool | Use |
|---|---|
| LeakSanitizer (part of ASan) | Reports unreachable allocations at exit |
| heaptrack (Linux) | Records every allocation with stacks; GUI shows leaks, peak memory, temporary allocations |
| jemalloc/tcmalloc heap profiling (`jeprof`, `pprof`) | Sampled allocation profiles in production |
| `bytehound`, Massif (Valgrind) | Memory over time |
| eBPF `memleak` (BCC) | Outstanding allocations of a running process with stacks |

## Ownership discipline in C

Large C codebases survive through conventions that Rust later turned into language rules:

- **Document ownership** in every API: who frees the returned pointer? (`/* caller must free */`, `_borrowed` vs `_owned` naming.)
- Pair `create`/`destroy` functions per type; free in reverse order of acquisition (goto cleanup — Chapter 1).
- Set pointers to NULL after freeing when they remain reachable (`free(p); p = NULL;`).
- **Reference counting** for shared objects (CPython's `Py_INCREF`/`Py_DECREF`, GLib's `g_object_ref`, the kernel's `kref`).
- **Arenas/memory contexts** for request or query lifetimes (PostgreSQL's `MemoryContext`, Apache's APR pools): allocate freely, destroy the whole arena at the end — whole classes of leaks disappear.
- Bounded string and buffer types with lengths.

## What comes next

Programs are built from many source files and libraries joined together. Chapter 3 covers the toolchain: compilation stages, object files, static and dynamic linking, ELF and ABIs.

!!! summary "Chapter summary"
    - Stack allocation is free but short-lived and size-limited; heap allocation is flexible but needs explicit ownership.
    - malloc implementations (ptmalloc2 bins, tcache, arenas; jemalloc, tcmalloc, mimalloc) trade speed, contention and fragmentation; `MALLOC_ARENA_MAX` and allocator swaps fix real memory bloat.
    - Memory-safety bugs — overflows, out-of-bounds reads (Heartbleed), use-after-free, double free, uninitialized reads, leaks, size overflows — are exploitable.
    - Find them with ASan/UBSan/MSan/TSan in tests, Valgrind for unmodified binaries, fuzzing with sanitizers for parsers, and heap profilers for leaks; harden production builds.
    - Survive C with ownership conventions: documented ownership, create/destroy pairs, reference counting and arenas.

!!! exercise "Exercises"
    1. Write programs with a heap overflow, a use-after-free and a leak; compile with `-fsanitize=address` and read each report.
    2. Measure RSS of a multi-threaded allocation-heavy program with glibc malloc, `MALLOC_ARENA_MAX=2`, jemalloc and mimalloc (`LD_PRELOAD`).
    3. Write a libFuzzer target for a small length-prefixed message parser with a deliberate bounds bug; let the fuzzer find it.
    4. Implement an arena allocator (bump pointer with chunk list) and use it for a request-scoped JSON parser; compare speed with malloc/free.
    5. Use `heaptrack` or eBPF `memleak` on a long-running process and identify its top allocation sites.

!!! quiz "Quiz"
    1. Why is use-after-free often exploitable rather than just a crash?
    2. What does `realloc` do when it cannot grow in place, and what bug does that cause?
    3. Why do roughly 70% of serious security bugs in large C/C++ codebases relate to memory safety?
    4. Why might a program that frees all its memory still show high RSS?
    5. How does fuzzing with sanitizers find bugs that unit tests miss?
