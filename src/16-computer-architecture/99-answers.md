# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## Data at the Bit Level: Integers, Floating Point and Memory Layout

**Checkpoint.** Little-endian stores the least significant byte first, so −2 (`0xFFFFFFFE`) appears as `feffffff`.

1. It wraps to −2,147,483,648 in two's complement hardware. C declares signed overflow undefined (letting compilers optimise as if it never happens); Java defines wrap-around.
2. A double has a 53-bit significand: every integer up to 2⁵³ is exact, but larger 64-bit values lose low bits. `MAX_SAFE_INTEGER` is 2⁵³ − 1 = 9,007,199,254,740,991.
3. 24 bytes (1 + 7 padding + 8 + 1 + 7 padding). Ordering `int64 b; char a; char c;` gives 16 bytes.
4. 3 bytes (U+20B9 is in the 3-byte range). JavaScript strings count UTF-16 code units, and U+20B9 is a single code unit.
5. `x != 0 && (x & (x - 1)) == 0`.

## Instruction Sets and Reading Assembly

**Checkpoint.** Optimised code keeps values in registers instead of reloading them from the stack each iteration.

1. Arguments in `rdi`, `rsi`, `rdx`, `rcx`, `r8`, `r9`; the return value in `rax`.
2. `call` pushes the return address and jumps to the function; `ret` pops the address and jumps back to it.
3. The compiler used a conditional move (`cmov`) or a SIMD `max` instruction, which avoids branch mispredictions on unpredictable data.
4. The C library places the system call number in `rax` and arguments in registers, executes the `syscall` instruction, which switches to kernel mode, runs the kernel handler, and returns the result in `rax`.
5. `-O0` stores and reloads every variable from memory on each iteration and does no unrolling or vectorisation; `-O2` keeps values in registers and may vectorise.

## Inside the CPU Core: Pipelines, Branch Prediction and Out-of-Order Execution

**Checkpoint.** With sorted data the branch becomes predictable, so almost no mispredictions occur.

1. The dependency chain through `sum`: each addition waits for the previous one (floating-point add latency is about 4 cycles). Four accumulators create four independent chains the core can overlap.
2. About 15–20 cycles: the pipeline must discard the wrongly speculated instructions and refill from the correct path.
3. The predictor learns long runs of the same outcome, so mispredictions drop from about 50% to almost none.
4. Speculatively executed instructions that are later discarded still leave traces in the cache, which can be measured to leak secret data.
5. SMT threads share the core's execution units; if both need the same units, they compete, so SMT helps mostly when threads stall on memory or use different resources.

## The Memory Hierarchy: Caches, Locality and the TLB

**Checkpoint.** Each step in the graph marks the point where the working set no longer fits in a cache level.

1. C stores rows contiguously; row-wise access uses every byte of each cache line, while column-wise access jumps by a row's length, using one element per line fetched.
2. 4 MB ÷ 64 B ≈ 62,500 misses; the hardware prefetcher detects the sequential pattern and fetches lines ahead, hiding most of the latency.
3. Each node may be anywhere in memory, so each step is a dependent cache miss the prefetcher cannot predict; arrays are contiguous and prefetchable.
4. Pages of 2 MB or 1 GB instead of 4 KB, so one TLB entry covers much more memory. Large in-memory workloads with random access (databases, JVM heaps, analytics) benefit.
5. Each element is a pointer to a separate `Integer` object, so summing chases pointers (cache misses) and unboxes, while `int[]` is contiguous primitive values.

## Multicore: Cache Coherence, Memory Ordering, Atomics and NUMA

**Checkpoint.** Adjacent counters share a cache line, so every increment forces the line to move between cores.

1. `count++` is load, add, store; two threads can load the same value, both add 1, and both store, losing one increment.
2. The cache line bounces between cores on every increment (contention). Use per-thread (or per-core) counters summed when read, as in `LongAdder`.
3. Without ordering, another thread may see the pointer to the object published before the object's fields are written, and use a partly constructed object. Use acquire/release semantics (`volatile` in Java, atomics in C++).
4. 1 / (0.1 + 0.9/16) = 1 / 0.15625 = 6.4×.
5. Remote memory access has higher latency (often 1.5–2×) and lower bandwidth. Pin threads and allocate memory on the same NUMA node (`numactl`, NUMA-aware allocators).

## Data Parallelism: SIMD, GPUs and Accelerators

**Checkpoint.** A 256-bit register holds 8 single-precision floats, so one instruction adds 8 pairs.

1. Each iteration depends on the previous result (a loop-carried dependency), so the values cannot be computed independently in parallel lanes.
2. Threads in a warp execute the same instruction together; when they take different branches, the paths run one after another with some threads idle, reducing throughput.
3. Copying data to the GPU and launching kernels costs microseconds to milliseconds, far more than the work itself; GPUs win only with large amounts of parallel work.
4. Generating each token reads all model weights from memory; at small batch sizes, the arithmetic per byte is low, so speed is limited by memory bandwidth.
5. Threads for independent tasks or chunks on multiple cores; SIMD for the same operation on contiguous arrays within a core; GPU for very large, regular, parallel computations (matrices, images) where transfer costs are amortised.

## Storage and I/O Hardware: DRAM, SSDs, Disks, PCIe and Network Cards

**Checkpoint.** NVMe SSDs have many internal channels; parallel requests keep them busy, while queue depth 1 exposes one request's full latency.

1. Flash must be erased in large blocks before rewriting; with little free space, garbage collection copies valid data constantly, increasing write amplification and latency.
2. Not yet: the data is in the page cache and can be lost in a crash or power failure; it is durable only after `fsync`/`fdatasync` (and the device's cache is flushed).
3. They acknowledge flushes from a volatile cache without power-loss protection, so data reported as durable can be lost when power fails.
4. Each random access needs a head movement (seek, several ms) and rotation delay (about 4 ms at 7,200 RPM), about 5–10 ms per I/O.
5. Sequential appends are cheaper (fewer flushes, better batching, less write amplification) and the log can be fsync'd in groups, while data pages are written later in the background.

## Measuring What the Hardware Does: Counters, Profilers, Roofline and Honest Benchmarks

**Checkpoint.** The pointer-chasing benchmark has very low IPC with high cache misses; the unsorted branch benchmark shows high branch-misses.

1. The core is mostly stalled, usually on memory (cache misses) or mispredictions. Check cache-miss and branch-miss counters and use top-down analysis.
2. The compiler removes code whose result is unused (dead-code elimination); use the result or a benchmark harness's "black hole" function.
3. 0.25 × 100 GB/s = 25 GFLOP/s, far below peak: it is memory-bound, so improving data reuse (arithmetic intensity) matters more than faster arithmetic.
4. Results vary with frequency scaling, caches, background activity and JIT warm-up; a distribution shows typical and worst-case behaviour and whether differences are real.
5. Copying large request or response buffers repeatedly (serialisation, string concatenation, buffer resizing) and copying between kernel and user space instead of streaming or zero-copy.
