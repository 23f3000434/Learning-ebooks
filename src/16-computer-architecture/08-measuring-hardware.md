# Measuring What the Hardware Does: Counters, Profilers, Roofline and Honest Benchmarks

## Where we are

Chapters 1–7 explained how each piece of hardware works. This chapter turns that into a method for real performance work: hardware performance counters (`perf stat`), sampling profilers and flame graphs, the roofline model for classifying compute-bound versus memory-bound code, and benchmarks you can trust. It deepens the measurement chapters of Books 04 and 07.

Ideas this chapter uses:

- **Profiler**: a tool that records where a program spends time, usually by sampling the call stack (Book 07, Chapter 2).
- **Variance and warm-up**: run-to-run noise and the slower first iterations before caches and JIT compilers settle (Book 07, Chapter 6).
- **Arithmetic intensity**: operations per byte moved (Chapter 6).

## The problem

Most performance work fails in one of two ways: people optimize the wrong thing because they guessed, or they "prove" an optimization with a benchmark that measures something else (the compiler deleted the loop, the data was cached, the CPU was turbo-boosting). This chapter gives you the tools to see what the hardware is doing and the discipline to trust your numbers.

## First principle: measure, classify the bottleneck, then change one thing

Every performance investigation follows the same loop:

1. **Measure** the real workload (time, throughput, latency percentiles).
2. **Profile** to find where time goes (which functions, which lines).
3. **Classify** why that code is slow using hardware counters (compute, memory, branches, front end, I/O, waiting on locks).
4. **Change one thing** that addresses that cause.
5. **Re-measure** with a sound benchmark and keep the change only if it helps.

## Hardware performance counters

Every modern CPU has a **performance monitoring unit (PMU)** that counts events: cycles, instructions retired, cache misses at each level, branch mispredictions, TLB misses, stalls. Reading them costs almost nothing. On Linux, `perf` is the standard interface.

```text
$ perf stat -d ./myprogram
 Performance counter stats for './myprogram':

          2,431.18 msec task-clock                #    0.999 CPUs utilized
     9,874,512,330      cycles                    #    4.062 GHz
    12,120,447,901      instructions              #    1.23  insn per cycle
     2,210,334,112      branches
        41,203,775      branch-misses             #    1.86% of all branches
     4,402,118,557      L1-dcache-loads
       610,377,201      L1-dcache-load-misses     #   13.87% of all L1-dcache accesses
        98,120,442      LLC-loads
        61,551,904      LLC-load-misses           #   62.73% of all LL-cache accesses

       2.433012441 seconds time elapsed
```

How to read it:

| Metric | Healthy for typical code | Suggests |
|---|---|---|
| **IPC** (instructions per cycle) | 1.5–4 on modern cores | < 1: stalls — usually memory, sometimes branches or dependency chains |
| Branch miss rate | < 1–2% | High: unpredictable branches (Chapter 3) |
| L1 miss rate | < 5% | High: poor locality (Chapter 4) |
| LLC (last-level cache) misses | Low absolute count | High: going to DRAM; check data layout, working set |
| dTLB misses | Low | High: huge working set with random access; consider huge pages |

The example has IPC 1.23 and many LLC misses — it is memory-bound. Optimizing arithmetic would not help; improving locality would.

### Top-down analysis

Raw counters are hard to combine. **Top-down microarchitecture analysis** (developed at Intel, now also on AMD and ARM via `perf`) divides every pipeline slot into four categories:

```text
$ perf stat --topdown -a -- ./myprogram        # or: perf stat -M TopdownL1
  retiring   bad speculation   frontend bound   backend bound
     28.1%              4.3%             9.7%          57.9%
```

| Category | Meaning | Next step |
|---|---|---|
| **Retiring** | Useful work | If high, reduce instruction count (better algorithm, SIMD) |
| **Bad speculation** | Work thrown away (mispredicts) | Fix branches |
| **Front-end bound** | Not enough instructions fetched/decoded | Code size, i-cache, PGO |
| **Back-end bound** | Instructions waiting on execution units or memory | Drill down: memory-bound vs core-bound |

Intel VTune, AMD uProf and Arm's Streamline/Performix tools report the same hierarchy with more detail.

## Sampling profilers

Counters tell you *what kind* of problem; profilers tell you *where*. A **sampling profiler** interrupts the program periodically (e.g., 99 times per second per CPU, or every N cache misses) and records the current call stack.

```text
$ perf record -F 99 -g -- ./myprogram          # sample stacks at 99 Hz
$ perf report --stdio --no-children | head -20
  38.12%  myprogram  myprogram   [.] hash_lookup
  21.40%  myprogram  libc.so.6   [.] __memcmp_avx2_movbe
  11.02%  myprogram  myprogram   [.] parse_record
   ...
```

You can sample on hardware events instead of time to find **where** cache misses happen:

```text
$ perf record -e LLC-load-misses -g -- ./myprogram
$ perf annotate hash_lookup        # shows the exact instructions that miss
```

### Flame graphs

A **flame graph** (Brendan Gregg) draws sampled stacks as nested boxes: x-axis width is the proportion of samples, y-axis is stack depth. The widest boxes at the top are where time is spent.

```text
$ perf record -F 99 -a -g -- sleep 30
$ perf script | stackcollapse-perf.pl | flamegraph.pl > cpu.svg
```

Profilers for every runtime produce flame graphs:

| Runtime | Profiler |
|---|---|
| Native (C, C++, Rust, Go) | `perf`, `pprof` (Go), Instruments (macOS), VTune |
| JVM | async-profiler, Java Flight Recorder (Book 26) |
| Node.js | `--cpu-prof`, `0x`, Clinic.js (Book 07) |
| Python | `py-spy`, `scalene`, `austin` |
| Whole system, continuously | Parca, Pyroscope/Grafana, Datadog/Polar Signals (eBPF-based continuous profiling) |

**Off-CPU** profiling finds time spent **waiting** (locks, I/O, sleep), which CPU profiles do not show: `offcputime` from BCC/bpftrace, or wall-clock mode in async-profiler. A service with high latency and low CPU usage is waiting, not computing.

!!! challenge "Checkpoint: classify a bottleneck"
    Run `perf stat -e cycles,instructions,cache-misses,branch-misses` (or Instruments on macOS) on two programs from earlier checkpoints: the pointer-chasing benchmark and the sorted/unsorted branch benchmark. You are ready to continue if you can state each program's IPC and say which hardware limit (memory latency or branch prediction) dominates, with the counter that proves it.

## The roofline model

The roofline model answers: "how fast could this kernel possibly run on this machine?"

- **Peak compute** P (FLOP/s) — e.g., 128 GFLOP/s per AVX2 core.
- **Peak memory bandwidth** B (bytes/s) — e.g., 20 GB/s per core from DRAM.
- **Arithmetic intensity** I = operations ÷ bytes moved from memory.

**Attainable performance = min(P, B × I).**

```text
performance
(GFLOP/s)
   128 ┤                    ___________________  ← compute roof
       │                  /
       │                /
       │              /   ← memory roof: slope = bandwidth
       │            /
       │          /
       └────────┴──────────────────────────── arithmetic intensity (FLOP/byte)
              6.4 = ridge point (128 / 20)
```

Examples:

| Kernel | Intensity | Bound by |
|---|---|---|
| `y[i] = a*x[i] + y[i]` (float) | 2 FLOP / 12 bytes ≈ 0.17 | Memory: max ≈ 20 × 0.17 = 3.3 GFLOP/s |
| Sum of a double array | 1 FLOP / 8 bytes = 0.125 | Memory |
| Dense matrix multiply, n = 4096, blocked | Hundreds of FLOP/byte | Compute |

If your kernel already reaches the memory roof, making the arithmetic faster is pointless — move fewer bytes instead (smaller types, compression, fusion of multiple passes into one). Intel Advisor and NVIDIA Nsight Compute draw rooflines automatically.

## Writing benchmarks you can trust

### Common ways benchmarks lie

| Problem | What happens | Fix |
|---|---|---|
| **Dead-code elimination** | The compiler sees the result is unused and deletes the work; the benchmark measures nothing | Consume results (`benchmark::DoNotOptimize`, JMH `Blackhole`, return/print the result) |
| **Constant folding** | Inputs known at compile time; result precomputed | Load inputs at run time |
| **No warm-up** | JIT not yet compiled, caches cold, CPU frequency low | Warm-up iterations; frameworks handle this |
| **Measuring cached data** | Tiny data stays in L1 | Benchmark realistic sizes |
| **Timer resolution** | Measuring 50 ns operations with a millisecond timer | Run many iterations per measurement |
| **Frequency scaling and turbo** | Results vary 10–30% | Fixed governor (`cpupower frequency-set -g performance`), disable turbo for comparisons, or run long enough and report variance |
| **Noisy neighbours** | Other processes, cloud tenants | Dedicated/isolated cores (`taskset`, `isolcpus`), repeat runs |
| **Single run** | Random variation looks like improvement | Many runs, report median and spread; use statistical comparison |
| **Different builds** | Debug vs release, different flags | Benchmark the exact production build |

### Use a framework

| Language | Framework |
|---|---|
| C++ | Google Benchmark, nanobench |
| Rust | Criterion, `divan` |
| Java/JVM | **JMH** — handles JIT warm-up, dead-code elimination, forks (Book 26) |
| Go | `testing.B` (`go test -bench . -benchmem`), compare with `benchstat` |
| JavaScript | `mitata`, `tinybench`; Node's `--allow-natives-syntax` for V8 internals |
| Python | `pyperf`, `pytest-benchmark`, `timeit` |
| CLI programs | `hyperfine` (warm-up, many runs, statistical summary) |

```text
$ hyperfine --warmup 3 'rg -c ERROR big.log' 'grep -c ERROR big.log'
Benchmark 1: rg -c ERROR big.log
  Time (mean ± σ):     212.4 ms ±   4.1 ms    [User: 151.3 ms, System: 160.2 ms]
Benchmark 2: grep -c ERROR big.log
  Time (mean ± σ):     689.7 ms ±   9.8 ms    [User: 540.1 ms, System: 148.9 ms]
Summary
  rg -c ERROR big.log ran 3.25 ± 0.08 times faster than grep -c ERROR big.log
```

### Micro-benchmarks versus the real system

A micro-benchmark isolates one function; the real system has other code competing for caches, branch predictors and memory bandwidth. A function that is 2× faster in isolation might make no difference in production — or the reverse. Always confirm with an end-to-end measurement (load test, canary deployment with metrics — Book 07).

## A worked investigation

A log-processing service takes 40 s for a batch; the team expected 10 s.

1. **Measure**: `perf stat` shows IPC 0.6 and a 70% LLC miss rate → memory-bound.
2. **Profile**: `perf record` shows 55% of time in `HashMap.get` called from aggregation code.
3. **Inspect**: the map is `HashMap<String, Stats>` with 30 million keys; each lookup hashes a `String`, follows a pointer to the bucket's node, then to the key's `String` object, then to its byte array, then to the `Stats` object — 4–5 dependent cache misses per lookup.
4. **Change**: pre-intern keys to integer IDs in an earlier pass; use an open-addressing primitive map from `int` to an index into parallel `long[]` arrays (structure of arrays).
5. **Re-measure**: IPC 1.9, LLC misses down 6×, batch time 11 s.

No algorithmic complexity changed; the data layout did.

## Checklist

- Know your hardware: `lscpu`, cache sizes, core count vs threads, NUMA nodes, memory channels, disk type.
- Start with end-to-end metrics, then `perf stat`, then `perf record`/flame graphs.
- Classify: retiring, bad speculation, front end, back end (memory vs core), or off-CPU waiting.
- Use the roofline to know the ceiling.
- Benchmark with a framework, realistic data and repeated runs; confirm in production.

## What comes next

Book 16 is complete: you understand the hardware from bits to cores, caches and devices. Book 17 covers the operating system, the software layer that shares this hardware among programs: system calls, processes and threads, scheduling, virtual memory, file systems and I/O.

!!! summary "Chapter summary"
    - Hardware counters (via `perf stat`) reveal IPC, cache, branch and TLB behaviour at near-zero cost; low IPC with many LLC misses means memory-bound.
    - Top-down analysis splits pipeline slots into retiring, bad speculation, front-end bound and back-end bound.
    - Sampling profilers and flame graphs show where time goes; off-CPU profiling shows waiting.
    - The roofline model bounds performance by compute peak and memory bandwidth × arithmetic intensity.
    - Benchmarks lie through dead-code elimination, missing warm-up, unrealistic data, frequency scaling and single runs; use frameworks (JMH, Criterion, Google Benchmark, hyperfine) and confirm end to end.

!!! summary "Book 16 summary"
    You can now explain how data is represented at the bit level, read the assembly your compiler and JIT produce, reason about pipelines, branch prediction and out-of-order execution, design data layouts for caches and TLBs, understand coherence, memory ordering, atomics and NUMA, recognize when SIMD and GPUs help, choose and use storage and I/O hardware correctly, and measure all of it with counters, profilers and honest benchmarks. Next: **Book 17 — Operating Systems**, which builds processes, memory, files and I/O on top of this hardware.

!!! exercise "Exercises"
    1. Run `perf stat -d` on three programs you use (a compiler, a database query, a Node.js script). Classify each as compute-, memory- or branch-bound.
    2. Generate a CPU flame graph for a real service under load and identify the top three functions. Then generate an off-CPU flame graph and compare.
    3. Compute the arithmetic intensity of a matrix-vector multiply and place it on the roofline of your machine.
    4. Write a deliberately broken benchmark that the compiler optimizes away, show that it reports an impossible speed, then fix it with your language's framework.
    5. Use `hyperfine` to compare two implementations of a command-line tool, with and without warm-up, and explain any difference.

!!! quiz "Quiz"
    1. A program has an IPC of 0.3 on a core capable of 4. What does that suggest, and what would you check next?
    2. Why can a microbenchmark that computes a value and never uses it report impossibly fast results?
    3. Using the roofline model: a kernel does 0.25 FLOPs per byte on a machine with 100 GB/s bandwidth and 1 TFLOP/s peak. What is its maximum performance and what limits it?
    4. Why should you report a distribution (median and percentiles over many runs) rather than one benchmark run?
    5. A flame graph shows 40% of time in `memcpy`. Name two possible causes in a backend service.
