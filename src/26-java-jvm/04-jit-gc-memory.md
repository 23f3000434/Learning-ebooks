# HotSpot JIT, Garbage Collection Tuning and Memory Problems

## Where we are

Chapter 3 covered concurrency. This chapter covers performance and memory in HotSpot: the tiered JIT (C1, C2, inlining, escape analysis, deoptimisation from Book 25, Chapter 6), the garbage collectors (G1, ZGC, Shenandoah, Parallel, from Book 25, Chapter 7) and how to tune them, reducing allocation, and diagnosing `OutOfMemoryError`s and leaks.

Ideas this chapter uses:

- **Tiered compilation**: quick compilation first, optimised recompilation of hot code later (Book 25, Chapter 6).
- **Generational GC**: collecting young objects frequently and old objects rarely (Book 25, Chapter 7).
- **Heap dump**: a snapshot of all objects in the heap and their references.

## The problem

Two services run the same code. One responds with a p99 of 40 ms; the other spikes to 900 ms every few minutes and gets OOM-killed once a week. The difference is in JVM configuration and allocation behaviour: heap size relative to the container, collector choice, a leak in a static map, or a hot method that never got inlined. This chapter shows what the HotSpot JIT does with your code, how to read GC logs, and how to diagnose every kind of `OutOfMemoryError`.

## First principle: the JVM's performance comes from profile-guided JIT compilation and generational garbage collection; you tune them by measuring — compilation logs, GC logs, allocation profiles and heap dumps — and by allocating less, not by copying flags from blog posts

## The HotSpot JIT

### Tiers

```text
level 0  interpreter            collects invocation and back-edge counters
level 1  C1, no profiling       trivial methods (getters)
level 2  C1, limited profiling
level 3  C1, full profiling     types seen at call sites, branch counts, null-ness
level 4  C2                     optimizing compiler using the profile
```

A typical method goes 0 → 3 → 4. It reaches C1 after roughly 200 invocations (or loop iterations at a back edge) and C2 after roughly 5,000–15,000; the thresholds adapt to how busy the compiler queues are. Since Java 22, **Graal** can replace C2 in some distributions (Oracle GraalVM's JIT), and it is especially good at optimizing streams and lambdas.

Watch it happen:

```text
$ java -XX:+PrintCompilation -jar app.jar | grep Pricing
   1245  812       3       com.acme.Pricing::total (48 bytes)
   1302  901       4       com.acme.Pricing::total (48 bytes)
   1303  812       3       com.acme.Pricing::total (48 bytes)   made not entrant
```

The columns are: milliseconds since start, compile ID, tier, method, bytecode size. "Made not entrant" means the old tier-3 version was replaced. A later "made not entrant" on a tier-4 version is a **deoptimization**: an assumption failed.

### What C2 does with your code

| Optimization | Effect | How code helps or hurts it |
|---|---|---|
| **Inlining** | Copies callee bodies into callers; the most important optimization, enabling all others | Small methods inline (≤ 35 bytes of bytecode always; hot methods up to 325 bytes, `FreqInlineSize`); huge methods (> 8,000 bytes) are not compiled at all; deep call chains hit `MaxInlineLevel` |
| **Monomorphic / bimorphic call sites** | If profiling sees one (or two) receiver classes at a virtual call, C2 inlines them with a type check | Megamorphic sites (3+ types) become slower vtable/itable calls and block inlining |
| **Class hierarchy analysis** | If only one implementation of an interface is loaded, calls are devirtualized | Loading a second implementation later triggers deoptimization |
| **Escape analysis + scalar replacement** | Objects that never escape a compiled method (after inlining) are not allocated: their fields become locals in registers | Fails if the object is stored in a field, passed to a non-inlined method, or used as a lock that escapes |
| **Lock elision and coarsening** | Removes locks on non-escaping objects; merges adjacent lock regions | |
| **Loop optimizations** | Unrolling, range-check elimination, loop-invariant hoisting, auto-vectorization (SuperWord) of simple array loops | Keep loops simple with `int` counters over arrays |
| **Intrinsics** | Hand-written machine code for known methods: `System.arraycopy`, `String.equals`, `Math` functions, `Arrays.equals/mismatch`, CRC32, AES, `Integer.bitCount`, `StringLatin1.indexOf` | Prefer JDK methods over hand-written loops for these operations |
| **Uncommon traps** | Branches never taken during profiling are not compiled; reaching one deoptimizes | Rare paths that become common later trigger recompilation |

Inspect inlining decisions:

```text
$ java -XX:+UnlockDiagnosticVMOptions -XX:+PrintInlining -jar app.jar
  @ 12   com.acme.Order::totalCents (5 bytes)   accessor
  @ 27   com.acme.TaxRules::apply (412 bytes)   hot method too big
  @ 40   java.util.List::get (0 bytes)          megamorphic call site
```

JITWatch visualizes these logs (`-XX:+LogCompilation`) against your source and bytecode.

The **Vector API** (incubator since Java 16, still incubating in Java 25) expresses SIMD explicitly when auto-vectorization is not enough: it is used in ML libraries, compression and search engines (Lucene uses it for vector similarity).

### Deoptimization storms and warm-up

Warm-up behaviour is visible in production metrics:

- Latency is high for the first minute after deploy and CPU is high while C1 and C2 compile, often 1–2 cores.
- A **code cache full** warning (`CodeCache is full. Compiler has been disabled.`) means compiled code no longer fits. The JIT stops compiling and performance collapses. Raise `-XX:ReservedCodeCacheSize` (for example to 512m for huge applications) and monitor `jcmd <pid> Compiler.codecache`.
- Repeated deoptimization of a hot method (seen in `PrintCompilation` or the JFR `jdk.Deoptimization` event) often comes from a call site that becomes megamorphic, or from loading new classes late.

Mitigations are discussed in Book 25, Chapter 6, and Chapter 6 of this book: warm-up requests before readiness, slow start in the load balancer, AOT caches and CRaC.

## Garbage collection in HotSpot

Collector algorithms are explained in Book 25, Chapter 7. This section is about choosing and tuning them in HotSpot.

| Collector | Flag | Choose when |
|---|---|---|
| **G1** (default) | `-XX:+UseG1GC` | General-purpose services, heaps from ~2 GB to tens of GB, pause target 50–200 ms acceptable |
| **ZGC** (generational) | `-XX:+UseZGC` | Latency-sensitive services, large heaps; pauses below 1 ms at the cost of some throughput and memory headroom |
| Shenandoah | `-XX:+UseShenandoahGC` | Low-latency alternative (Red Hat, Amazon Corretto builds) |
| Parallel | `-XX:+UseParallelGC` | Batch jobs where total throughput matters, not pauses |
| Serial | `-XX:+UseSerialGC` | Small heaps (< ~200 MB) and single-CPU containers — the JVM picks it automatically there |

**Ergonomics** warning: if the JVM sees fewer than 2 CPUs or less than ~1.8 GB of memory, it considers the machine a "client" machine and chooses **SerialGC**, even for a server application. Many small Kubernetes pods (1 CPU, 1 GiB) silently run Serial GC with long pauses. Check with `java -XX:+PrintFlagsFinal -version | grep -E 'Use.*GC '` in the container, and set the collector explicitly.

### Enabling and reading GC logs

```bash
-Xlog:gc*,gc+age=trace,safepoint:file=/var/log/app/gc.log:time,uptime,level,tags:filecount=10,filesize=50m
```

A G1 young collection in the log:

```text
[2026-03-14T10:22:31.512+0000][3600.104s][info][gc,start    ] GC(812) Pause Young (Normal) (G1 Evacuation Pause)
[2026-03-14T10:22:31.512+0000][3600.104s][info][gc,heap     ] GC(812) Eden regions: 150->0(148)
[2026-03-14T10:22:31.512+0000][3600.104s][info][gc,heap     ] GC(812) Survivor regions: 8->10(19)
[2026-03-14T10:22:31.512+0000][3600.104s][info][gc,heap     ] GC(812) Old regions: 410->412
[2026-03-14T10:22:31.531+0000][3600.123s][info][gc          ] GC(812) Pause Young (Normal) (G1 Evacuation Pause) 2272M->1690M(4096M) 19.214ms
```

How to read it:

- Eden was emptied: live young objects were copied to survivor regions, and some were promoted to old.
- Heap usage went from 2,272 MB to 1,690 MB out of 4,096 MB committed, with a 19 ms pause.
- Old regions grew by only 2, which is healthy. If old regions grow after every young collection, objects are being promoted that should have died young, or there is a leak.

Patterns that signal trouble:

| Log pattern | Meaning | Action |
|---|---|---|
| `Pause Full (G1 Compaction Pause)` | G1 could not keep up; a stop-the-world full collection of the whole heap (seconds on large heaps) | Heap too small for the live set, leak, or humongous allocations; increase heap or find the leak |
| `To-space exhausted` / evacuation failure | No free regions to copy survivors into | More heap headroom; lower `InitiatingHeapOccupancyPercent` |
| `Humongous` regions growing | Objects ≥ half a region (e.g. 2 MB+ byte arrays with 4 MB regions) allocated directly in old space | Larger `-XX:G1HeapRegionSize`, or avoid huge arrays (stream instead of buffering) |
| Young pauses growing over time | More live data in young gen each cycle, or large remembered sets | Check allocation and retention |
| ZGC `Allocation Stall` | Application allocating faster than ZGC can reclaim | More heap headroom, more GC threads, or allocate less |

Analyse logs visually with GCeasy, GCViewer or JDK Mission Control; Prometheus metrics from Micrometer (`jvm_gc_pause_seconds`, `jvm_memory_used_bytes`) show trends across a fleet.

### Tuning principles

1. **Size the heap from the live set.** After a full GC (or from old-gen occupancy after mixed collections), measure live data. G1 is comfortable with a heap of 2–3× the live set, and ZGC prefers more headroom.
2. **Set `-Xms` equal to `-Xmx`** in servers. This avoids resizing, and in containers memory must be reserved anyway. Use `-XX:+AlwaysPreTouch` to fault in pages at startup when predictable latency matters more than startup time.
3. **Set one goal.** For G1, set `-XX:MaxGCPauseMillis=100` and let it adapt young-generation size. Avoid setting young-generation sizes (`-Xmn`) with G1, because that disables its adaptation.
4. **Change one flag at a time**, and measure under realistic load.
5. **Reduce allocation.** That is usually the biggest win (next section).

!!! challenge "Checkpoint: find a leak"
    Write a service with a leak (a static map that grows on every request), run it with a small heap and `-XX:+HeapDumpOnOutOfMemoryError`, and analyse the dump with Eclipse MAT or VisualVM. You are ready to continue if the dominator tree points to your map and you can name the path from a GC root to it.

## Allocation: the cheapest GC is the one that does not happen

Allocation in the JVM is fast: each thread bumps a pointer in its **TLAB** (thread-local allocation buffer). But allocation rate drives GC frequency, and objects that survive long enough to be copied or promoted cost real work. A service allocating 2 GB/s triggers young collections constantly.

Find allocation hot spots with an allocation profiler, which shows which code paths allocate the most bytes: async-profiler in `-e alloc` mode, or JFR's `jdk.ObjectAllocationSample` events (Chapter 5).

Common fixes:

- Avoid boxing in hot paths. Use primitive streams, primitive collections and `int` counters.
- Reuse buffers: `StringBuilder` with `setLength(0)`, and pooled `ByteBuffer`s in network code (Netty does this).
- Stream large payloads instead of materializing them. For example, Jackson's streaming `JsonParser` for huge files, and JDBC `fetchSize` with cursors instead of loading 1,000,000 rows into a `List`.
- Avoid accidental copies: `substring` on huge strings, `new ArrayList<>(list)` in loops, `String.format` in hot logging paths (use parameterized logging: `log.debug("order {} total {}", id, total)` does not format when debug is off).
- Cache immutable, frequently built values, such as formatters, compiled regex `Pattern`s and ObjectMapper instances (thread-safe once configured).

## Diagnosing OutOfMemoryError

The message after `java.lang.OutOfMemoryError:` tells you which memory ran out:

| Message | Meaning | Diagnosis |
|---|---|---|
| `Java heap space` | The heap is full of live objects | Heap dump: leak or genuinely large data |
| `GC overhead limit exceeded` | Spending > 98% of time in GC recovering < 2% (Parallel GC) | Same as above: near-full heap |
| `Metaspace` | Class metadata exhausted the limit | Class-loader leak, unbounded generated classes |
| `Direct buffer memory` | `MaxDirectMemorySize` reached | Netty/NIO buffer leak; Netty's `-Dio.netty.leakDetection.level=paranoid` in tests |
| `unable to create native thread` | OS refused a new thread (memory, `ulimit -u`, container pids limit) | Thread leak: thread dump, count threads by name prefix |
| `Requested array size exceeds VM limit` | Array larger than ~2³¹ elements | Algorithm bug or unbounded input |
| (no Java error; container restarted, exit code 137) | **Kernel OOM killer** — the process exceeded the container memory limit | Non-heap memory: NMT (Chapter 2); reduce heap percentage |

### Heap dump analysis

Configure every production JVM to dump on OOM:

```bash
-XX:+HeapDumpOnOutOfMemoryError -XX:HeapDumpPath=/dumps -XX:+ExitOnOutOfMemoryError
```

`ExitOnOutOfMemoryError` makes the process exit so the orchestrator restarts it. A JVM that keeps running after an OOM is in an undefined state.

Take a dump of a live process (this pauses it for seconds on large heaps):

```bash
jcmd <pid> GC.heap_dump /dumps/app-$(date +%s).hprof
jcmd <pid> GC.class_histogram | head -20        # quick look without a full dump
```

```text
 num     #instances         #bytes  class name
   1:      18452311      738092440  [B                     (byte arrays: string contents)
   2:      18450012      442800288  java.lang.String
   3:       9224801      295193632  com.acme.session.SessionEntry
   4:       9224801      221395224  java.util.concurrent.ConcurrentHashMap$Node
```

Nine million `SessionEntry` objects in a `ConcurrentHashMap` is a clue on its own. Open the dump in **Eclipse MAT**:

- The **dominator tree** shows which objects keep the most memory alive. For example, `SessionRegistry.sessions` retains 1.6 GB.
- **Path to GC roots** shows why it is alive. Here the chain is the static field `SessionRegistry.INSTANCE`, then `sessions`, then the map's table.
- The fix: entries were added on login but only removed on explicit logout. Use a bounded cache with expiry (Caffeine: `Caffeine.newBuilder().maximumSize(100_000).expireAfterAccess(Duration.ofMinutes(30)).build()`).

Compare two dumps or histograms taken minutes apart to see which classes grow. Note that heap dumps contain secrets and personal data such as tokens, passwords and user records: treat them as sensitive, restrict access and delete them after analysis.

### Memory leaks that are not in the heap

- **Metaspace growth**: class loaders retained after redeploys (application servers), or a framework generating a new proxy class per call. `jcmd <pid> VM.metaspace` and `-Xlog:class+load` show which classes are loaded.
- **Thread leaks**: executors created per request and never shut down. Thread counts climb steadily, which is visible in `jvm_threads_live_threads`.
- **Native memory growth with glibc**: many malloc arenas fragment native memory in multi-threaded JVMs (seen with compression libraries and JNI). `MALLOC_ARENA_MAX=2` or jemalloc often fixes RSS growth that NMT does not explain.

## What comes next

Chapter 5 covers measuring Java performance properly: from the outside in, then with JFR, async-profiler and JMH microbenchmarks.

!!! summary "Chapter summary"
    - HotSpot compiles hot methods through tiers (interpreter → C1 with profiling → C2); `PrintCompilation`, `PrintInlining`, JITWatch and JFR show its decisions.
    - Inlining enables everything: keep hot methods small, call sites monomorphic, loops simple; C2 adds escape analysis, lock elision, loop optimizations, vectorization and intrinsics; watch for deopt storms and a full code cache.
    - Choose G1 for general use, ZGC for low latency, Parallel for batch; set the collector explicitly because small containers silently get Serial GC.
    - Read GC logs for pause causes, promotion trends, full GCs, evacuation failures, humongous objects and allocation stalls; size heap from the live set, set Xms = Xmx, one pause goal.
    - Reducing allocation (boxing, copies, materialized data, formatting) is the most effective GC tuning.
    - Each OutOfMemoryError message points to a specific memory area; dump heaps on OOM, analyse dominators and GC-root paths in MAT, bound caches, and investigate metaspace, threads and native memory separately.

!!! exercise "Exercises"
    1. Write a method that is inlined, then make its call site megamorphic with three implementations; observe the change with `-XX:+PrintInlining` and measure with JMH.
    2. Run a service in a container with 1 CPU and 1 GiB and check which GC the JVM selected; set G1 explicitly and compare pause times.
    3. Enable GC logging on a service under load, find the slowest pause, and explain its cause from the log lines.
    4. Create a leak with a static map, trigger `OutOfMemoryError` with heap dump enabled, and find the leak's path to GC roots in Eclipse MAT.
    5. Profile allocations of an endpoint with async-profiler `-e alloc`, remove the top two allocation sources, and measure the change in GC frequency.

!!! quiz "Quiz"
    1. What does escape analysis allow the JIT to do?
    2. A service on G1 has 300 ms pauses with a 32 GB heap. What would you check, and when would you switch to ZGC?
    3. What does "GC overhead limit exceeded" mean?
    4. Why can setting `-Xms` equal to `-Xmx` help production services?
    5. A heap is 70% full right after each full GC and slowly rising. What does this suggest?
