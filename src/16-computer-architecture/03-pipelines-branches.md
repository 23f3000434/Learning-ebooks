# Inside the CPU Core: Pipelines, Branch Prediction and Out-of-Order Execution

## Where we are

Chapter 2 showed the instructions. This chapter shows how one core runs them fast: pipelining overlaps instructions, branch prediction guesses which way code goes, superscalar and out-of-order execution run several independent instructions per cycle, and speculative execution runs ahead (with the security consequences of Spectre). It ends with what limits a real loop.

Ideas this chapter uses:

- **Clock cycle**: one tick of the CPU clock; at 3 GHz a cycle is about 0.33 ns.
- **Instructions per cycle (IPC)**: how many instructions complete per cycle on average; modern cores can reach 4 or more.
- **Dependency**: an instruction that needs the result of an earlier one and cannot start until it is ready.

## The problem

A modern core runs at 3–5 GHz, so one cycle is 0.2–0.33 ns. Yet the same loop can run at 4 instructions per cycle on one input and at 0.5 on another. Two famous examples:

1. Summing elements of an array that are greater than 128 runs **several times faster when the array is sorted** first (about 6× in the well-known Stack Overflow measurement) — same instructions, same data, different order.
2. The Spectre vulnerability (2018) let one program read another's memory through a CPU feature designed purely for speed.

Both come from how a core executes instructions internally. This chapter explains the mechanisms that decide how many instructions per cycle (IPC) your code achieves.

## First principle: overlap work, and guess instead of waiting

A single instruction passes through several steps: fetch it from memory, decode it, read its inputs, execute, access memory, write the result. If a core did one instruction at a time, most of its circuits would sit idle. Every modern core uses three ideas:

1. **Pipelining**: different instructions are in different steps at the same time.
2. **Superscalar execution**: several instructions start in the same cycle.
3. **Speculation**: when the core does not know what comes next (a branch, a load), it **predicts** and keeps working; if the prediction was wrong, it throws the work away.

## Pipelining

A classic 5-stage pipeline:

```text
cycle:        1    2    3    4    5    6    7
instr 1:      IF   ID   EX   MEM  WB
instr 2:           IF   ID   EX   MEM  WB
instr 3:                IF   ID   EX   MEM  WB
IF = fetch, ID = decode/read registers, EX = execute, MEM = memory access, WB = write back
```

After the pipeline fills, one instruction **completes** per cycle even though each takes 5 cycles. Real cores have 14–20+ stages so each stage is short and the clock can be fast.

Pipelines stall on **hazards**:

| Hazard | Cause | Example | Hardware fix |
|---|---|---|---|
| **Data** | An instruction needs a result not yet computed | `add r1, r2, r3` then `sub r4, r1, r5` | **Forwarding** (pass results directly between stages); stall if a load is not ready |
| **Control** | The next instruction depends on a branch not yet resolved | `if (x > 0)` | **Branch prediction** |
| **Structural** | Two instructions need the same unit | Two divides, one divider | More units, or stall |

## Branch prediction

A branch is resolved late in the pipeline (10–20 cycles after fetch). Waiting would waste those cycles on every branch — and about one instruction in five is a branch. So the core **predicts** the direction and target, fetches from there, and keeps going.

- **Correct prediction**: no cost.
- **Misprediction**: all work after the branch is discarded; cost is about **15–20 cycles** on modern x86 and ARM cores.

Modern predictors (TAGE-like designs, perceptron predictors) remember the history of each branch and of recent branches, and reach **95–99% accuracy** on typical code. They fail on branches that are genuinely random.

### The sorted-array experiment

```c
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

#define N (32 * 1024 * 1024)

static int cmp(const void *a, const void *b) { return *(const int *)a - *(const int *)b; }

int main(int argc, char **argv) {
    int *data = malloc(N * sizeof(int));
    srand(42);
    for (int i = 0; i < N; i++) data[i] = rand() % 256;
    if (argc > 1) qsort(data, N, sizeof(int), cmp);     /* ./branch sorted */

    clock_t start = clock();
    long long sum = 0;
    for (int rep = 0; rep < 10; rep++)
        for (int i = 0; i < N; i++)
            if (data[i] >= 128) sum += data[i];          /* the branch */
    printf("sum=%lld time=%.2fs\n", sum, (double)(clock() - start) / CLOCKS_PER_SEC);
}
```

Compiled with `gcc -O1` (so the compiler keeps the branch), results on a modern x86 laptop look like this (your exact numbers will differ):

```text
$ ./branch          sum=... time=1.10s     # random order
$ ./branch sorted   sum=... time=0.33s     # sorted
```

`perf stat` shows why:

```text
$ perf stat -e branches,branch-misses ./branch
       690,000,000      branches
       168,000,000      branch-misses     #   24.3% of all branches
$ perf stat -e branches,branch-misses ./branch sorted
       690,000,000      branches
           600,000      branch-misses     #    0.09% of all branches
```

Each of the 335 million iterations has two branches: the loop branch (always predictable) and the `if`. With random data the `if` is a coin flip, so the predictor is wrong about half the time: ~168 million mispredictions × ~17 cycles ≈ 2.9 billion wasted cycles, about 0.7 s at 4 GHz. Sorted, the branch is "false" for the first half and "true" for the second — perfectly predictable.

At `-O2`/`-O3`, GCC and Clang often convert this `if` into a conditional move or vectorized code, and both versions become fast. That is a lesson too: **check what the compiler did** before concluding.

### Writing predictable code

- Avoid data-dependent branches in hot loops over random data; use branch-free arithmetic (`cmov`, masks, `min`/`max`).

```c
/* branch-free version of the hot loop */
int t = (data[i] - 128) >> 31;      /* -1 if data[i] < 128, else 0 (arithmetic shift) */
sum += ~t & data[i];
```

- Sort or partition data so that items taking the same path are processed together (process all "active" users, then all "inactive").
- Move rare checks (errors, assertions) out of the hot path; compilers lay out `likely` paths sequentially. GCC/Clang `__builtin_expect`, C++20 `[[likely]]`/`[[unlikely]]` and profile-guided optimization (PGO) give hints.
- **Indirect branches** (virtual method calls, function pointers, `switch` jump tables, interpreter dispatch) are predicted by target too. A call site that always calls the same implementation is cheap; one that cycles through many types is not. JITs exploit this with inline caches (Book 26).

## Superscalar and out-of-order execution

A modern high-end core can fetch and decode 4–8 instructions per cycle and has many execution units: several integer ALUs, branch units, load and store units, floating-point/SIMD units. To use them, it executes instructions **out of order**:

```text
In-order front end          Out-of-order engine                          In-order retirement
fetch → decode → rename ──► reservation stations / scheduler ──► execution units ──► reorder buffer ──► retire
                              (instructions wait for inputs)       (run when ready)      (results committed in program order)
```

Key structures:

| Structure | Purpose | Typical size (2024–2026 big cores) |
|---|---|---|
| **Register renaming** | Maps the 16/32 architectural registers to hundreds of physical registers, removing false dependencies (two unrelated uses of `rax`) | 200–400 physical integer registers |
| **Reorder buffer (ROB)** | Tracks every in-flight instruction so results can be committed in program order | 300–600+ entries |
| **Scheduler** | Holds instructions until their inputs are ready, then sends them to a free unit | 100–200 entries |
| **Load/store queues** | Track memory operations in flight | 100+ loads, 60+ stores |

Because of this, a core can have hundreds of instructions in flight and continue working **past a cache miss** on independent instructions. Results still **retire** in program order, so the program behaves as if instructions ran one at a time — except for timing (see Spectre below) and for what other cores observe (Chapter 5).

### Dependency chains limit speed, not instruction count

```c
/* Version A: one long dependency chain */
double s = 0;
for (int i = 0; i < n; i++) s += a[i];          /* each add waits for the previous */

/* Version B: four independent chains */
double s0 = 0, s1 = 0, s2 = 0, s3 = 0;
for (int i = 0; i < n; i += 4) {
    s0 += a[i]; s1 += a[i+1]; s2 += a[i+2]; s3 += a[i+3];
}
double s = s0 + s1 + s2 + s3;
```

A floating-point add has a **latency** of about 3–4 cycles but a **throughput** of 2 per cycle. Version A is limited by latency: one add every ~4 cycles. Version B keeps four adds in flight and runs roughly 3–4× faster on data in cache. The compiler will not do this transformation for floats by itself (because it changes rounding — Chapter 1) unless you allow it with `-ffast-math` or `-fassociative-math`. For integers it can and does.

This is the core idea of **instruction-level parallelism (ILP)**: performance comes from independent work the core can overlap. Latency/throughput tables for every instruction on every microarchitecture are published by Agner Fog (agner.org/optimize) and uops.info.

### Typical instruction costs (modern x86, order of magnitude)

| Operation | Latency (cycles) | Notes |
|---|---|---|
| Integer add, logic, shift | 1 | Several per cycle |
| Integer multiply | 3 | 1 per cycle |
| 64-bit integer divide | 10–20 on newest cores, 40–90 on older | Avoid in hot loops; compilers replace division by constants with multiply + shift |
| Floating add / multiply / FMA | 3–5 | 2 per cycle |
| Floating divide / sqrt | 10–20 | |
| L1 cache load | 4–5 | |
| Branch mispredict | 15–20 | Pipeline flush |
| L3 cache hit | 30–50 | |
| DRAM access | 200–400 (60–100 ns) | Chapter 4 |

The last row is the reason Chapter 4 exists: one cache miss to DRAM costs as much as hundreds of arithmetic instructions.

!!! challenge "Checkpoint: measure a misprediction"
    Run the classic experiment: sum the elements of a large random array that are ≥ 128, first unsorted then sorted, in C or Java (disable auto-vectorisation or use a language where it does not apply). You are ready to continue if the sorted version is several times faster and you can explain why with branch prediction, and what `perf stat` shows for `branch-misses`.

## Speculative execution and Spectre

The core executes instructions **before it knows they should run** — after a predicted branch, or after a load whose address is not yet confirmed. If the guess is wrong, register results are discarded. But side effects on the **cache** remain: data that was loaded speculatively is now cached, and the program can detect that by timing memory accesses.

Spectre variant 1 in its simplest form:

```c
if (x < array1_size)                    /* predictor trained to expect "true" */
    y = array2[array1[x] * 4096];       /* x is out of bounds this time */
```

1. The attacker trains the branch predictor with valid `x` values.
2. Then passes a malicious `x` that points outside `array1` at a secret byte.
3. The CPU predicts "in bounds", speculatively reads the secret byte, and loads `array2[secret * 4096]` into the cache.
4. The branch resolves, the CPU discards the results — but one line of `array2` is now cached.
5. The attacker times accesses to each `array2[k * 4096]`; the fast one reveals `secret = k`.

Consequences you meet as an engineer:

- Operating systems added mitigations (KPTI, retpolines, IBRS) that made system calls more expensive — some I/O-heavy workloads lost 5–30% performance in 2018.
- Browsers reduced timer precision and introduced **site isolation** (each site in its own process) and **cross-origin isolation** headers (COOP/COEP) required for `SharedArrayBuffer` (Book 09, Chapter 4).
- Cloud providers do not run different customers' VMs on sibling hyperthreads of the same core.
- Compilers offer `-mspeculative-load-hardening` and code uses `array_index_nospec()` in the Linux kernel.

Meltdown (also 2018) exploited Intel cores that speculatively read kernel memory from user mode; it was fixed by separating kernel and user page tables (KPTI) and in later hardware.

## Simultaneous multithreading (Hyper-Threading)

One physical core can present two **hardware threads** (logical CPUs). They share execution units, caches and the branch predictor; each has its own registers. When one thread stalls on a cache miss, the other uses the idle units.

- Gain: typically 0–30% more throughput for mixed workloads; sometimes negative for workloads that compete for cache.
- `nproc` and `lscpu` show logical CPUs; "8 vCPUs" in the cloud usually means 4 physical cores with 2 threads each.

```text
$ lscpu | grep -E 'Model name|Thread|Core|Socket'
Model name:            AMD EPYC 9R14
Thread(s) per core:    2
Core(s) per socket:    48
Socket(s):             1
```

This matters for capacity planning: a service that uses 50% of all logical CPUs may already be using most of the physical execution resources.

## Frequency, power and turbo

CPUs run at variable frequency. Under light load a core can **turbo** to 5+ GHz; when all cores are busy, or when wide AVX-512 instructions run on some (mostly older Intel) chips, frequency drops. Power is roughly proportional to frequency × voltage², and voltage rises with frequency, so the last 20% of frequency costs a disproportionate amount of power and heat.

Practical consequences:

- Benchmarks must control frequency scaling (fixed performance governor, warm-up), or results vary by 10–30%.
- Laptops throttle under sustained load; do not trust long benchmarks on a laptop on battery.
- Efficiency cores (Intel E-cores, ARM "little" cores, Apple efficiency cores) are slower; the OS scheduler decides where threads run (Book 17).

## Putting it together: what limits a loop

When a hot loop is slow, it is limited by one of these, and each has a different fix:

| Bottleneck | Symptom (from `perf`) | Fix |
|---|---|---|
| Front end (instruction fetch/decode) | Low IPC, many i-cache/iTLB misses, large code | Smaller hot code, PGO, avoid huge inlined functions |
| Branch mispredictions | High `branch-misses` | Branch-free code, sort/partition data |
| Dependency chains (latency) | Low IPC, few misses | Multiple accumulators, restructure math |
| Execution ports (throughput) | High IPC, near the core's width | Fewer instructions, SIMD (Chapter 6) |
| Memory (cache misses) | High `cache-misses`, low IPC | Better locality (Chapter 4) |

Intel's **Top-Down Microarchitecture Analysis** method classifies cycles into exactly these buckets (front-end bound, bad speculation, back-end bound memory/core, retiring); `perf stat --topdown` and Intel VTune report it directly (Chapter 8).

## What comes next

A core can run several instructions per cycle only if their data arrives in time. Most of the time it does not: memory is about 100 times slower than the core. Chapter 4 covers the memory hierarchy, which decides real-world performance more than any other hardware feature.

!!! summary "Chapter summary"
    - Cores pipeline instructions, issue several per cycle, and execute out of order with renamed registers and a reorder buffer, retiring in program order.
    - Branch predictors are 95–99% accurate; a mispredict costs ~15–20 cycles. Random, data-dependent branches in hot loops are slow — sorted data or branch-free code fixes them.
    - Throughput is limited by dependency chains: independent work (multiple accumulators) lets the core overlap operations.
    - Integer divide, float divide and especially cache misses are expensive compared with adds and multiplies.
    - Speculative execution leaves traces in caches; Spectre and Meltdown turned that into data leaks, and their mitigations changed OS, browser and cloud behavior.
    - SMT shares one core between two hardware threads; frequency varies with load and power, which affects benchmarks.

!!! exercise "Exercises"
    1. Run the sorted/unsorted experiment at `-O1` and `-O3`. Use `perf stat -e branches,branch-misses` and Compiler Explorer to explain the difference.
    2. Implement the single-accumulator and four-accumulator float sums. Measure on an array that fits in L1 (8 KB) and one that does not fit in L3 (1 GB). Explain why the speedup disappears for the large array.
    3. Write a micro-benchmark calling a virtual method on an array of objects of 1 type, 2 types and 8 types in random order (Java or C++). Explain the results using indirect branch prediction.
    4. Read your CPU's model with `lscpu` and look up its pipeline width and reorder-buffer size on WikiChip or Chips and Cheese.

!!! quiz "Quiz"
    1. A loop computes `sum += a[i]` and runs at about one iteration per 4 cycles. What limits it, and how does using four separate accumulators help?
    2. Approximately how many cycles does a branch misprediction cost on a modern core, and why?
    3. Why can a sorted array make a branchy loop much faster, even though it does the same work?
    4. In one sentence, what does Spectre exploit?
    5. Two threads on the same physical core (SMT) both run floating-point-heavy loops. Why might each get much less than full speed?
