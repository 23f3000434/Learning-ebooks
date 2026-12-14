# The Memory Hierarchy: Caches, Locality and the TLB

## Where we are

Chapter 3 showed that a core can do several operations per cycle. This chapter shows why it often waits instead: main memory takes about 100 ns (300 cycles). Caches (L1, L2, L3) keep recently used data close, the TLB caches address translations, and locality in your data structures decides whether those caches help. These ideas explain the performance differences you measured in Books 04 and 07.

Ideas this chapter uses:

- **Latency vs bandwidth**: time for one access versus amount of data per second (Book 06, Chapter 1).
- **Locality**: temporal (reusing recent data) and spatial (using nearby data).
- **Virtual address**: the address a program uses, translated to a physical address by hardware (Book 17, Chapter 4 explains this fully).

## The problem

Two loops do exactly the same arithmetic on the same 2D array — one walks it row by row, the other column by column. On a 4096 × 4096 array of `int`, the column version is typically **5–20× slower**. A Java `LinkedList` traversal is several times slower than an `ArrayList` traversal with the same number of elements. A hash table with 10 million entries can be slower per lookup than one with 10 thousand, though both are "O(1)".

None of this shows up in Big-O analysis. It all comes from one fact: **getting data from memory takes far longer than computing with it**, and hardware hides this only when your access pattern cooperates.

## First principle: small memories are fast, big memories are slow, so keep the data you use next in the small ones

Physics forces a trade-off: storage that is fast (close to the core, built from SRAM) is small and expensive; storage that is large (DRAM, SSD) is far away and slow. So computers stack several levels:

| Level | Typical size (2025 desktop/server core) | Latency | Bandwidth per core (rough) |
|---|---|---|---|
| Registers | ~200 physical × 8 bytes | 0 cycles | — |
| L1 data cache | 32–64 KB per core | 4–5 cycles (~1 ns) | 100+ GB/s |
| L2 cache | 1–2 MB per core (up to 16 MB shared on Apple M-series clusters) | 12–16 cycles (~3–4 ns) | ~60 GB/s |
| L3 cache (last-level) | 16–128 MB shared by many cores (more with AMD 3D V-Cache) | 40–70 cycles (~10–20 ns) | ~30 GB/s |
| DRAM | 16 GB – 2+ TB | 60–120 ns (200–400 cycles) | 10–20 GB/s per core; 50–600 GB/s per socket |
| NVMe SSD | TBs | 20–100 µs | 3–14 GB/s |
| Network (same data center) | — | 50–500 µs round trip | 1–50 GB/s |

You can see your own machine's cache sizes:

```text
$ lscpu --caches
NAME ONE-SIZE ALL-SIZE WAYS TYPE        LEVEL SETS PHY-LINE COHERENCY-SIZE
L1d       48K     768K   12 Data            1   64        1             64
L1i       32K     512K    8 Instruction     1   64        1             64
L2         2M      32M   16 Unified         2 2048        1             64
L3        36M      36M   12 Unified         3 49152       1             64
$ sysctl -a | grep cachesize     # macOS equivalent
```

## How a cache works

### Cache lines

Caches do not store individual bytes. They store **cache lines** of **64 bytes** (on x86 and most ARM; Apple M-series use 128-byte lines). When you read one `int`, the whole 64-byte line containing it is loaded. Reading the next 15 `int`s is then nearly free.

This makes **spatial locality** — using data that is next to data you just used — the most important property of fast code.

### Sets and associativity

A cache is organized as **sets**, each holding a fixed number of lines (**ways**). An address decides which set a line goes into:

```text
64-bit address:  [ tag ........................ | set index (e.g. 6 bits) | offset (6 bits) ]
                                                   which set                  byte within the 64-byte line
```

For the L1d above: 48 KB / 64-byte lines = 768 lines, in 64 sets of 12 ways. Address bits 6–11 choose the set; the line can go into any of that set's 12 ways. When the set is full, a line is evicted (usually an approximation of least-recently-used).

Consequence: if your program repeatedly touches more than 12 addresses that map to the **same set**, they evict each other even though the cache as a whole is mostly empty. This is a **conflict miss**. It happens with power-of-two strides: walking down a column of a matrix whose rows are exactly 4096 bytes apart hits the same few sets every time. Padding each row by one cache line (e.g., 4096 + 64 bytes) can make such code several times faster.

### The three kinds of misses

| Miss type | Cause | Fix |
|---|---|---|
| **Compulsory** (cold) | First access to a line | Prefetching; touch less data |
| **Capacity** | Working set larger than the cache | Blocking/tiling; smaller data structures |
| **Conflict** | Too many hot lines mapping to the same set | Avoid power-of-two strides; padding |

### Writes

Caches are **write-back**: a store modifies the line in the cache and marks it **dirty**; it is written to the next level only when evicted. A store to a line not in the cache first **reads** the line (write-allocate), so writing a large array you never read still costs read bandwidth — unless you use **non-temporal (streaming) stores**, which `memset`/`memcpy` implementations use automatically for very large sizes.

### Hardware prefetching

Cores detect access patterns — sequential, or fixed stride — and fetch lines **before** you ask. This is why a sequential scan over a 1 GB array runs close to DRAM bandwidth (~10–20 GB/s per core) even though each individual DRAM access takes 80 ns: many lines are in flight at once.

Prefetchers cannot predict **pointer chasing** (`node = node->next`), where the next address is known only after the current load completes. Each step is a full memory latency: 80 ns × 10 million nodes = 0.8 s, versus ~10 ms to scan an equally large contiguous array.

## Experiments you can run

### Row-major versus column-major

C, C++, Java, NumPy (by default), Rust and Go store 2D arrays **row by row** (row-major). Fortran, MATLAB, Julia and R store column by column.

```c
#define N 4096
static int a[N][N];

long rows(void) {                    /* sequential: a[0][0], a[0][1], ... */
    long s = 0;
    for (int i = 0; i < N; i++)
        for (int j = 0; j < N; j++) s += a[i][j];
    return s;
}

long cols(void) {                    /* stride of N*4 = 16 KB between accesses */
    long s = 0;
    for (int j = 0; j < N; j++)
        for (int i = 0; i < N; i++) s += a[i][j];
    return s;
}
```

Typical results on a 2024-era x86 core (`gcc -O2`):

```text
rows: 0.010 s     (64 MB read at ~6.5 GB/s; sequential, prefetched, vectorized)
cols: 0.140 s     (every access a different cache line and a conflict-heavy stride)
```

`perf stat -e L1-dcache-load-misses,LLC-load-misses` shows the column version missing on nearly every access. The same effect exists in Java (`int[][]` is an array of row arrays) and NumPy (iterating `arr[:, j]` in Python loops over a C-ordered array).

### Measuring latency at each level

A pointer-chasing benchmark over a randomly shuffled cycle of pointers measures pure latency for each working-set size:

```c
/* build a random cyclic permutation of `n` slots, each holding the index of the next */
size_t *next = malloc(n * sizeof *next);
/* ... fill with a random single cycle (Sattolo's algorithm) ... */
size_t p = 0;
for (long k = 0; k < 100000000; k++) p = next[p];   /* each load depends on the previous */
```

Plotting nanoseconds per step against working-set size gives a staircase:

```text
working set     ns per access
   16 KB            1.0      ← L1
  256 KB            3.5      ← L2
    8 MB           12        ← L3
  256 MB           85        ← DRAM (plus TLB misses)
    2 GB          110        ← DRAM with more TLB misses
```

Tools such as Intel's **Memory Latency Checker** and `lmbench`'s `lat_mem_rd` produce exactly this curve.

!!! challenge "Checkpoint: measure the hierarchy"
    Write a pointer-chasing benchmark that follows a random cycle through arrays of sizes from 16 KB to 1 GB and prints nanoseconds per access. You are ready to continue if your graph shows distinct steps that you can match to your CPU's L1, L2 and L3 sizes (check with `lscpu` or `sysctl hw`).

## The TLB: translation is cached too

Programs use **virtual addresses**; the hardware translates each to a physical address using **page tables** maintained by the OS (Book 17, Chapter 4). A page is usually 4 KB. Walking a 4-level page table on every access would need up to 4 extra memory reads, so CPUs cache recent translations in the **Translation Lookaside Buffer (TLB)**:

| TLB level | Entries (typical) | Coverage with 4 KB pages |
|---|---|---|
| L1 dTLB | 64–96 | 256–384 KB |
| L2 TLB (shared) | 1,500–3,000 | 6–12 MB |

A working set of several GB with random access misses the TLB constantly; each miss costs a **page walk** (tens of cycles if page-table entries are cached, hundreds if not).

The fix is **huge pages** (2 MB or 1 GB on x86): one TLB entry covers 512× more memory. Databases and JVMs use them:

- Linux **Transparent Huge Pages (THP)**: automatic; can cause latency spikes from compaction, which is why PostgreSQL, Redis and MongoDB docs historically recommended `madvise` mode or disabling it, and use explicit huge pages instead.
- PostgreSQL: `huge_pages = on` with pre-reserved `vm.nr_hugepages`.
- JVM: `-XX:+UseLargePages` or `-XX:+UseTransparentHugePages`.

Typical gains for large-memory random-access workloads (in-memory databases, JVM heaps of tens of GB) are 5–20%.

## Designing for locality

### Prefer contiguous arrays

| Structure | Memory layout | Traversal |
|---|---|---|
| `int[]`, `std::vector<int>`, `Vec<i32>` | Contiguous values | Fastest: sequential, prefetched, vectorizable |
| `ArrayList<Integer>` (Java) | Contiguous array of **references** to separately allocated `Integer` objects | Each element is a pointer dereference (often a cache miss) |
| `LinkedList`, tree nodes | Each node allocated separately, scattered | Pointer chasing: one miss per node |
| Python `list` of ints | Array of pointers to `PyLong` objects (28 bytes each) | Similar to `ArrayList<Integer>` |
| NumPy array | Contiguous raw values | Fast, vectorized in C |

Real-world rule: **an array scan beats a "smarter" pointer-based structure until n is quite large**. Bjarne Stroustrup's well-known measurement showed inserting into a sorted `vector` (with linear search and shifting) beating a `list` for every size tested, because the list's pointer chasing cost more than the vector's copying.

This is also why B-trees (Book 21) are used for databases and in-memory sorted maps in high-performance code (Rust's `BTreeMap`, Abseil's `btree_map`): each node holds many keys in one contiguous block, so a lookup touches a few cache lines instead of 20+ for a binary tree.

### Structure of arrays versus array of structures

```c
/* Array of Structures (AoS) */
struct Particle { float x, y, z, vx, vy, vz, mass; int id; };   /* 32 bytes */
struct Particle ps[1000000];
/* summing only mass touches every cache line but uses 4 of every 32 bytes */

/* Structure of Arrays (SoA) */
struct Particles { float *x, *y, *z, *vx, *vy, *vz, *mass; int *id; };
/* summing mass reads one dense array: 8x less memory traffic, and vectorizes */
```

Column-oriented databases (ClickHouse, Parquet files, DuckDB — Book 21 and 28) are SoA applied to tables: a query that reads 3 of 100 columns reads ~3% of the data. Game engines use the same idea in **entity-component systems**.

### Blocking (tiling)

Matrix multiplication `C = A × B` with the naive triple loop re-reads `B` from memory for every row of `A`. Splitting the matrices into blocks that fit in L1/L2 and finishing all work on a block before moving on reduces memory traffic by an order of magnitude. Optimized BLAS libraries (OpenBLAS, MKL, Apple Accelerate) run matrix multiplication at 80–90% of the CPU's peak arithmetic rate this way, versus 1–5% for the naive loop. NumPy calls these libraries; this is why `a @ b` in NumPy is thousands of times faster than nested Python loops, and dozens of times faster than naive C.

### Keep hot data small

- Smaller types: `int32` instead of `int64` when the range allows; `float32` instead of `float64` where precision allows (ML does this down to 8 and 4 bits).
- Split hot and cold fields: keep the fields used in the inner loop together and move rarely used fields to a separate structure.
- Compact hash tables (open addressing — Book 20) instead of chained buckets with node allocations. Google's SwissTable (`absl::flat_hash_map`), Rust's `HashMap` (hashbrown) and Go 1.24's maps are all open-addressing designs, chosen for cache behaviour.
- Indexes into arrays (32-bit) instead of 64-bit pointers in large graphs.

## Memory bandwidth: the other limit

Latency limits pointer chasing; **bandwidth** limits streaming. A server socket might provide 300–600 GB/s with 12 DDR5 channels, shared by 64–128 cores — about 4–8 GB/s per core when all are busy. A loop doing one addition per 8-byte value needs 8 bytes per add; at 4 GHz that is 32 GB/s per core for a single add per cycle. So simple streaming loops on large data are **memory-bound**, and adding cores stops helping once bandwidth is saturated.

The **roofline model** (Chapter 8) makes this precise using **arithmetic intensity** — operations per byte moved. Low-intensity code (sums, copies, most data processing) is bandwidth-bound; high-intensity code (matrix multiply, convolutions) can be compute-bound.

Practical consequence: compressing data in memory (dictionary encoding, bit packing, columnar compression) often makes analytics **faster**, because the CPU can decompress faster than DRAM can deliver uncompressed bytes.

## What this means in higher-level languages

| Situation | Effect | Better |
|---|---|---|
| Java `List<Integer>` / `Map<Long, Long>` with millions of entries | Boxed objects, pointer chasing, GC pressure | Primitive collections (`int[]`, fastutil, Eclipse Collections), or Valhalla value classes when available |
| JavaScript arrays of mixed types | V8 falls back to slower "dictionary" or boxed element kinds | Keep arrays homogeneous; use typed arrays (`Float64Array`) for numbers |
| Python loops over large data | Each element is a heap object; interpreter overhead | NumPy, Polars, Arrow — contiguous columnar buffers processed in C/Rust |
| ORM loading full objects to use one field | Moves 50× more data than needed | Select only needed columns |
| Microservices sending large JSON | Serialization and memory traffic dominate | Smaller payloads, binary formats for internal traffic |

## Common mistakes

| Mistake | Better |
|---|---|
| Choosing linked structures for "fast insertion" without measuring | Contiguous arrays first; measure |
| Iterating 2D arrays against their storage order | Match loop order to layout |
| Benchmarking with data that fits in cache, then deploying with data that does not | Benchmark realistic working-set sizes |
| Power-of-two strides in hot loops | Padding, or change traversal |
| Large, cold fields interleaved with hot fields | Split hot/cold data |
| Ignoring TLB misses for huge heaps | Huge pages for large-memory processes |

## What comes next

Caches work well for one core. With many cores, each has its own caches holding copies of the same data, and keeping them consistent has costs that surprise many programmers. Chapter 5 covers multicore hardware.

!!! summary "Chapter summary"
    - Memory is a hierarchy: L1 ~1 ns, L2 ~4 ns, L3 ~15 ns, DRAM ~80–100 ns. A DRAM miss costs as much as hundreds of instructions.
    - Caches move 64-byte lines, are set-associative, and suffer compulsory, capacity and conflict misses; writes are write-back with write-allocate.
    - Prefetchers make sequential and strided access fast; pointer chasing pays full latency per step.
    - The TLB caches address translations; huge pages extend its reach for large working sets.
    - Design for locality: contiguous arrays, structure of arrays, blocking, compact hash tables, hot/cold splitting, smaller types.
    - Streaming code is limited by memory bandwidth, which is shared by all cores; compression can speed it up.

!!! exercise "Exercises"
    1. Implement the row/column traversal in C and Java (and NumPy with a Python loop). Measure and explain each with `perf stat -e cache-misses`.
    2. Write the pointer-chasing benchmark and plot latency against working-set size from 4 KB to 1 GB. Mark your L1, L2, L3 sizes from `lscpu` on the plot.
    3. Compare summing 10 million values from an `int[]`, an `ArrayList<Integer>` and a `LinkedList<Integer>` in Java using JMH. Explain the ratios.
    4. Convert an AoS particle simulation to SoA; measure the time to update only positions.
    5. Implement naive and blocked matrix multiplication for 1024 × 1024 doubles and compare both with NumPy's `@`.

!!! quiz "Quiz"
    1. Why is iterating over a 2D array row by row in C much faster than column by column?
    2. A cache line is 64 bytes. How many cache misses does summing 1 million `int32` values sequentially cause, roughly, and why is it even fewer in practice?
    3. Why is a linked list slower to iterate than an array of the same elements even though both are O(n)?
    4. What are huge pages, and which workloads benefit?
    5. Why can Java's `ArrayList<Integer>` be much slower than `int[]` for summing?
