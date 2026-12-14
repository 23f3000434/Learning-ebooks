# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## Modern Java: The Language from Java 8 to Java 25

**Checkpoint.** Exhaustiveness checking turns "forgot a case" into a compile error.

1. A canonical constructor, accessors, `equals`, `hashCode` and `toString`, with final fields. It does not make referenced objects immutable (a record holding a `List` can still have that list changed) or validate inputs unless you add a compact constructor.
2. The compiler knows all variants and checks the switch covers them; a default branch silently swallows new variants.
3. It infers the local variable's static type from the initialiser; the variable is still statically typed and cannot change type.
4. They receive security and bug fixes for years from vendors, while non-LTS releases are superseded every six months.
5. `if (o instanceof String s) { ... }`.

## Inside the JVM: Class Loading, Bytecode, Memory Areas and Object Layout

**Checkpoint.** A `List<Integer>` stores references to separate boxed objects (each with a header); `int[]` stores 4-byte values contiguously.

1. `ClassNotFoundException`: explicit loading by name (reflection) failed. `NoClassDefFoundError`: a class present at compile time is missing at run time or failed to initialise.
2. A class's identity is its name plus its defining loader, so they are different types to the JVM.
3. Class metadata. Leaks happen when class loaders stay reachable (redeploying apps, dynamically generated classes, thread-locals holding loaders).
4. It limits only the Java heap; metaspace, thread stacks, code cache, direct buffers, GC structures and native libraries use memory outside it.
5. `iinc 1, 1`: the JVM has a dedicated instruction for incrementing a local variable by a constant.

## Java Concurrency: The Memory Model, java.util.concurrent and Virtual Threads

**Checkpoint.** `AtomicLong` is right when you need the exact current value atomically, such as for IDs or compare-and-set logic.

1. Without synchronisation, readers may see partly updated internal structures or stale values (the memory model gives no visibility guarantee), and concurrent resizing can corrupt it.
2. The function runs at most once per key atomically. It must be short and must not modify the same map, or it may deadlock or throw.
3. The common pool is sized to CPU cores and shared by the whole JVM; blocking tasks starve other users of it.
4. For CPU-bound work, or when a downstream limit (database connections, rate limits) caps concurrency anyway.
5. The memory model guarantees that other threads see correctly initialised `final` fields once the constructor finishes, without synchronisation, provided `this` did not escape during construction.

## HotSpot JIT, Garbage Collection Tuning and Memory Problems

**Checkpoint.** A leak is an object reachable from a GC root that the program no longer needs.

1. If an object never escapes a method, the JIT can allocate its fields in registers or on the stack (scalar replacement) and remove locks on it.
2. Check GC logs for pause causes (humongous allocations, evacuation failures, mixed collections), allocation rate and the pause-time goal. Switch to ZGC when consistently low pauses (under a few ms) matter more than a little throughput.
3. The JVM spends most of its time in GC while reclaiming very little memory, a sign that the heap is nearly full of live data.
4. It avoids heap resizing pauses and makes memory use predictable for container limits.
5. A memory leak (live data growing); take heap dumps at intervals and compare them.

## Profiling and Benchmarking Java: JFR, async-profiler and JMH

**Checkpoint.** Warm-up handles JIT compilation, forks handle run-to-run variation, and Blackhole prevents dead-code elimination.

1. It measures before JIT warm-up, may have its work removed as dead code, and ignores variance and GC effects.
2. It samples stacks using OS signals and perf events without safepoint bias, and covers native and kernel frames, allocations and locks.
3. A recording covering the incident with CPU samples, allocation, GC pauses, lock contention, thread states, I/O and exceptions, then compare with a normal period.
4. Patterns compiled repeatedly (`String.split` or `matches` in loops) instead of precompiled `Pattern`s, and patterns with catastrophic backtracking (Book 25, Chapter 1).
5. JIT decisions and memory layout vary between JVM runs; forks reveal and average this variation.

## Spring Boot Internals and Running Java in Production

**Checkpoint.** Lazy associations load one by one when accessed; a fetch join loads them in the same query.

1. Spring applies transactions through a proxy; a call from inside the class goes directly to `this`, bypassing the proxy.
2. The database has limited cores and disks; too many concurrent queries cause contention, context switching and lock waits. Small pools near (cores × 2) + disks often give the best throughput.
3. `-XX:MaxRAMPercentage` (for example 75) rather than a fixed heap, container awareness (default in modern JDKs), and limits for metaspace, direct memory and threads.
4. Classpath scanning, reflection and creating many beans at start-up. Lazy initialisation, AOT processing or GraalVM native images, and Class Data Sharing or CRaC.
5. It keeps the persistence session open during view rendering, so lazy loading can run queries from the web layer; this hides N+1 problems and holds connections longer.
