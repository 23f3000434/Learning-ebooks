# Parallel Programming: Speedup Laws, Work Stealing and Data Parallelism

## Where we are

Chapter 5 covered concurrency models. This chapter covers parallel speedup: Amdahl's and Gustafson's laws, the overheads that eat speedup (synchronisation, false sharing, memory bandwidth from Book 16), fork-join and work stealing, data-parallel libraries (Java parallel streams, Rayon, OpenMP), and how to measure scalability.

Ideas this chapter uses:

- **Speedup**: time on one core divided by time on p cores.
- **Sequential fraction**: the part of the work that cannot run in parallel (Book 16, Chapter 5).
- **Memory bandwidth**: the rate at which data can move from memory, shared by all cores (Book 16, Chapter 4).

## The problem

A data-processing job is moved from 8 cores to 64 and gets only 1.3× faster. A parallel sort is slower than the sequential one for arrays under 10,000 elements. A machine-learning preprocessing step uses one core of a 96-core server. Parallelism has hard limits and real overheads; knowing them tells you what speedup to expect and where to look when it does not appear.

## First principle: speedup is limited by the sequential fraction of the work, by coordination overhead and by shared resources such as memory bandwidth — so parallelize the large, independent parts and keep everything else small

## Amdahl's law

If a fraction **s** of a program's runtime is sequential and the rest parallelizes perfectly over **N** processors:

```text
speedup(N) = 1 / (s + (1 − s) / N)          maximum speedup = 1 / s
```

| Sequential fraction s | N = 8 | N = 64 | N = ∞ |
|---|---|---|---|
| 1% | 7.5× | 39.3× | 100× |
| 5% | 5.9× | 15.4× | 20× |
| 10% | 4.7× | 8.8× | 10× |
| 25% | 2.9× | 3.8× | 4× |

The 8 → 64 core job above (2.9× → 3.8×, only 1.3× better), with ~25% effectively sequential work (reading input on one thread, a final merge, a global lock), behaves exactly like the last row. The fix is to attack the sequential part, not to add cores.

## Gustafson's law

Amdahl assumes a fixed problem size. In practice, more processors are used for **bigger problems**: if the parallel part grows with N while the sequential part stays fixed, scaled speedup = s + (1 − s) × N. This is why large clusters are useful for big-data and HPC workloads even though Amdahl's numbers look discouraging: the sequential setup becomes a negligible fraction of a much larger job.

!!! challenge "Checkpoint: measure scaling"
    Parallelise a CPU-bound task (such as summing squares of 100 million numbers or image blurring) and measure time with 1, 2, 4 and all cores. You are ready to continue if you plot speedup against cores and can explain where it falls short of linear (sequential parts, memory bandwidth or overhead).

## Overheads that eat speedup

| Overhead | Example | Mitigation |
|---|---|---|
| Task creation and scheduling | Spawning a task per element | Coarser granularity (chunks of thousands of elements) |
| Synchronization | Locks around a shared result | Per-thread partial results, combined at the end (reduction) |
| Load imbalance | One chunk takes 10× longer | Smaller chunks, dynamic scheduling, work stealing |
| Memory bandwidth | Streaming large arrays: 8 cores saturate the memory bus | Cache blocking, compression, fewer passes over data |
| False sharing | Adjacent per-thread counters (Chapter 3) | Padding, local accumulation |
| NUMA effects | Threads on socket 0 reading memory allocated on socket 1 | First-touch allocation, `numactl`, thread pinning |
| Serial I/O | Reading one file sequentially before parallel compute | Split input, parallel reads, overlap I/O and compute |

**Memory-bound** code (simple operations over large arrays: summing, copying, scanning) often stops scaling at 4–8 cores per socket because DRAM bandwidth is shared (Book 16, Chapter 4). **Compute-bound** code (per-element heavy math, compression, cryptography) scales close to linearly with physical cores. SMT/hyper-threads add maybe 0–30%.

## Fork–join and work stealing

**Fork–join**: recursively split work into subtasks until they are small, run them in parallel, join results — divide and conquer (Book 20) in parallel.

**Work stealing** (Cilk, 1990s) schedules fork–join efficiently: each worker thread has a **deque** of tasks; it pushes and pops its own work at one end (LIFO — good cache locality), and idle workers **steal** from the other end of a random victim's deque (FIFO — they take the oldest, usually largest, tasks). Load balances automatically with little contention. Used by Java's `ForkJoinPool` (and parallel streams), Rust's **Rayon**, Tokio's and Go's schedulers, Intel TBB, .NET's TPL.

```rust
use rayon::prelude::*;

fn sum_of_squares(v: &[f64]) -> f64 {
    v.par_iter().map(|x| x * x).sum()          // Rayon splits the slice and work-steals across cores
}

fn parallel_quicksort<T: Ord + Send>(v: &mut [T]) {
    if v.len() <= 4096 { v.sort_unstable(); return; }   // sequential cutoff: below this, overhead dominates
    let mid = partition(v);
    let (left, right) = v.split_at_mut(mid);
    rayon::join(|| parallel_quicksort(left), || parallel_quicksort(&mut right[1..]));
}
```

(`partition` places the pivot at `mid`. Rayon also provides `par_sort_unstable` directly.)

Rust's borrow checker proves the two halves do not overlap (`split_at_mut`), so the parallel version is free of data races by construction.

Java:

```java
long count = Files.lines(Path.of("access.log"))
    .parallel()                                       // ForkJoinPool.commonPool()
    .filter(line -> line.contains(" 500 "))
    .count();
```

Caution with Java parallel streams: they share the **common pool** (size = cores − 1) across the whole JVM; blocking I/O inside them starves every other parallel stream, and small or poorly splittable sources (`LinkedList`, `Stream.iterate`) parallelize badly.

## Data parallelism patterns

| Pattern | Description | Example |
|---|---|---|
| **Map** | Apply a function to every element independently | Resize 10,000 images |
| **Reduce** | Combine elements with an associative operation | Sum, max, histogram merge |
| **Scan (prefix sum)** | All partial reductions; parallelizable in O(log n) steps | Stream compaction, radix sort on GPUs |
| **Stencil** | Each output depends on a neighbourhood | Image filters, simulations |
| **Partition / shuffle** | Group elements by key, then process groups | MapReduce, Spark (Book 28) |
| **Pipeline** | Stages run concurrently on a stream | Read → decompress → parse → aggregate |

Reductions need **associativity** (and often commutativity) because parallel execution groups elements differently. Floating-point addition is not associative: a parallel sum of the same numbers can differ in the last bits between runs or thread counts — matters for reproducibility in finance and ML (use Kahan or pairwise summation, fixed reduction orders, or integer fixed-point).

## Processes instead of threads

When threads cannot run in parallel (CPython with the GIL) or isolation matters, use processes:

```python
from concurrent.futures import ProcessPoolExecutor

def score(chunk):                       # CPU-bound pure function
    return sum(expensive(x) for x in chunk)

with ProcessPoolExecutor(max_workers=8) as pool:
    total = sum(pool.map(score, chunks_of(data, 10_000)))
```

Costs: arguments and results are pickled and copied between processes; process start-up (especially with `spawn`) takes tens of milliseconds. Send large data by shared memory (`multiprocessing.shared_memory`, memory-mapped files, Arrow buffers) rather than pickling. NumPy, Polars, PyTorch and similar libraries release the GIL inside native code and parallelize internally — often the easiest route to multi-core Python. Free-threaded CPython (3.13+, supported in 3.14) allows true thread parallelism for pure Python code, with extension compatibility still maturing.

## SIMD and GPUs, briefly

Parallelism also exists **within** a core (SIMD: one instruction on 4–16 values — Book 16, Chapter 6) and on **GPUs** (thousands of threads executing the same kernel on different data). Data-parallel loops over large arrays (numerics, image processing, ML) are often better served by vectorized libraries (NumPy, Polars, Eigen, BLAS) or GPU frameworks (CUDA, PyTorch, JAX, Triton) than by more CPU threads. A 96-core CPU might give 50× over one core on a well-parallelized workload; a GPU can give 10–100× more again on dense linear algebra.

## Measuring parallel performance

1. Measure the single-threaded baseline first, optimized.
2. Plot **speedup vs threads** (1, 2, 4, 8, 16...) and **efficiency** = speedup / threads. Efficiency falling below ~50% means overhead or a shared bottleneck.
3. Find the bottleneck: CPU profiles per thread, lock contention profiles (Chapter 2), memory bandwidth (`perf stat` with uncore/memory counters, Intel VTune, AMD uProf), load imbalance (per-thread busy time).
4. Watch for **turbo frequency effects**: one core runs faster than all cores together, which makes speedups look worse.
5. Repeat runs; parallel timings are noisy.

## What comes next

Concurrent code fails in ways that are hard to reproduce. The final chapter covers how to find these bugs: race detectors, systematic interleaving testing, stress testing and profiling contention.

!!! summary "Chapter summary"
    - Amdahl: the sequential fraction caps speedup (5% → at most 20×); Gustafson: bigger problems scale better with more processors.
    - Overheads: task creation, synchronization, load imbalance, memory bandwidth, false sharing, NUMA and serial I/O; memory-bound code stops scaling early.
    - Fork–join with work stealing (ForkJoinPool, Rayon, TBB) balances load with locality; use sequential cutoffs; beware Java's shared common pool.
    - Data-parallel patterns: map, reduce (associativity; floating-point reproducibility), scan, stencil, shuffle, pipeline.
    - Use processes or native libraries for CPU parallelism in CPython; send large data through shared memory.
    - SIMD and GPUs handle dense data parallelism; measure speedup and efficiency against an optimized single-thread baseline.

!!! exercise "Exercises"
    1. Measure a parallel sum over 1 billion `f64` values with Rayon (or Java parallel streams) for 1–N threads; plot speedup and identify where memory bandwidth limits it.
    2. Make the same job compute-bound (e.g., `sin(x) * cos(x)` per element) and compare the scaling curve.
    3. Find the sequential cutoff for a parallel merge sort where it beats the sequential version on your machine.
    4. Parallelize a log-processing script in Python with `ProcessPoolExecutor`, then with Polars; compare throughput and memory.
    5. Show that a parallel floating-point sum changes with the number of threads, and make it reproducible with a fixed chunking and pairwise summation.

!!! quiz "Quiz"
    1. With a 5% sequential fraction, what is the maximum speedup with unlimited cores?
    2. How does Gustafson's law give a more optimistic view, and when does it apply?
    3. How does work stealing balance load in fork-join pools?
    4. Why might a memory-bound parallel loop stop scaling at 4 cores on a 16-core machine?
    5. Why can `parallelStream()` on a small list be slower than a plain loop?
