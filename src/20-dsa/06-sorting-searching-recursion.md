# Sorting, Searching, Recursion and Backtracking

## Where we are

Chapter 5 covered graphs. This chapter covers sorting (quicksort, merge sort, heapsort, the hybrid algorithms real libraries use such as Timsort and pdqsort, counting and radix sorts, and external sorting for data larger than memory), searching beyond basic binary search, recursion and backtracking.

Ideas this chapter uses:

- **Comparison**: deciding the order of two items; comparison sorts need Ω(n log n) comparisons.
- **Stable sort**: one that keeps equal items in their original order.
- **Call stack**: memory used by recursive calls (Book 16, Chapter 2).

## The problem

Sorting is the most heavily optimized operation in computing: databases sort for `ORDER BY`, `GROUP BY`, merge joins and index builds; MapReduce and Spark shuffle by sorting; search engines merge sorted posting lists. Knowing which sort a library uses, when it is stable, what happens when data does not fit in memory, and how to exploit partial order lets you predict and fix performance. Recursion and backtracking are the general tools for exploring choices.

## First principle: comparison sorts need Ω(n log n) comparisons; practical speed comes from exploiting existing order, cache behaviour and key structure

## The algorithms

| Algorithm | Best | Average | Worst | Extra space | Stable | Notes |
|---|---|---|---|---|---|---|
| Insertion sort | O(n) | O(n²) | O(n²) | O(1) | Yes | Fastest for tiny or nearly sorted arrays; used inside hybrid sorts for n ≤ ~16–32 |
| Merge sort | O(n log n) | O(n log n) | O(n log n) | O(n) | Yes | Predictable; external sorting; linked lists |
| Quicksort | O(n log n) | O(n log n) | O(n²) | O(log n) | No | Fast in practice (in place, cache-friendly) |
| Heap sort | O(n log n) | O(n log n) | O(n log n) | O(1) | No | Guaranteed bound, but cache-unfriendly |
| **Timsort** | O(n) | O(n log n) | O(n log n) | O(n) | Yes | Python, Java (objects), Android, Swift (variant); exploits existing runs |
| **Introsort / pdqsort** | O(n) (pdq) | O(n log n) | O(n log n) | O(log n) | No | C++ `std::sort`, Rust `sort_unstable`, Go `sort` (pdqsort since 1.19) |
| Counting sort | O(n + k) | O(n + k) | O(n + k) | O(k) | Yes | Small integer key ranges |
| Radix sort | O(d·(n + b)) | | | O(n + b) | Yes (LSD) | Integers, fixed-length strings; GPU sorting |

### Merge sort

```python
def merge_sort(a):
    if len(a) <= 1:
        return a
    mid = len(a) // 2
    left, right = merge_sort(a[:mid]), merge_sort(a[mid:])
    out, i, j = [], 0, 0
    while i < len(left) and j < len(right):
        if left[i] <= right[j]:            # <= keeps equal elements in original order (stable)
            out.append(left[i]); i += 1
        else:
            out.append(right[j]); j += 1
    out.extend(left[i:]); out.extend(right[j:])
    return out
```

Merging is the key operation: it reads both inputs sequentially, which is why merge-based algorithms dominate external sorting and LSM compaction.

### Quicksort and partitioning

```python
import random

def quicksort(a, lo=0, hi=None):
    if hi is None: hi = len(a) - 1
    while lo < hi:
        p = partition(a, lo, hi)
        if p - lo < hi - p:                 # recurse into the smaller side → O(log n) stack
            quicksort(a, lo, p - 1); lo = p + 1
        else:
            quicksort(a, p + 1, hi); hi = p - 1

def partition(a, lo, hi):                   # Lomuto partition with a random pivot
    r = random.randint(lo, hi)
    a[r], a[hi] = a[hi], a[r]
    pivot, i = a[hi], lo
    for j in range(lo, hi):
        if a[j] < pivot:
            a[i], a[j] = a[j], a[i]; i += 1
    a[i], a[hi] = a[hi], a[i]
    return i
```

Quicksort's worst case is O(n²) when pivots are consistently bad (already sorted input with a "first element" pivot, or adversarial inputs). Defences: random or median-of-three pivots, and **introsort**, which switches to heap sort if recursion gets too deep. Many equal keys need **three-way partitioning** (`< pivot`, `= pivot`, `> pivot`), or the algorithm degrades to O(n²) on, for example, an array of status codes.

**pdqsort** (pattern-defeating quicksort) adds detection of sorted and reverse-sorted runs, branchless partitioning (avoiding mispredictions — Book 16), and adversarial-pattern defences. It is the default unstable sort in Rust and Go.

### Timsort

Timsort finds **runs** (already ascending, or strictly descending sequences it reverses), extends short runs with insertion sort to a minimum length (32–64), and merges runs with rules that keep merges balanced, using "galloping" (exponential search) when one run's elements win repeatedly. On real data — logs appended in nearly sorted order, lists re-sorted after small changes — it approaches O(n). Python (until 3.11; now **Powersort**, an improved merge policy) and Java's `Arrays.sort(Object[])` use it. Java uses dual-pivot quicksort for primitive arrays, where stability is irrelevant.

### Stability and multi-key sorting

A **stable** sort keeps equal elements in their original order. That lets you sort by several keys with successive sorts, least significant first:

```python
orders.sort(key=lambda o: o.created_at)     # secondary key first
orders.sort(key=lambda o: o.status)          # primary key; within a status, still by created_at
# or in one pass: orders.sort(key=lambda o: (o.status, o.created_at))
```

Instability shows up as bugs: paginated results with ties in the sort column returning rows in different orders on different pages. Always add a unique tiebreaker (`ORDER BY created_at, id`) in SQL and APIs.

### Non-comparison sorts

```python
def counting_sort(a, max_value):             # stable, O(n + k)
    count = [0] * (max_value + 1)
    for x in a: count[x] += 1
    for i in range(1, len(count)): count[i] += count[i - 1]   # positions
    out = [0] * len(a)
    for x in reversed(a):                    # reversed keeps it stable
        count[x] -= 1
        out[count[x]] = x
    return out
```

**LSD radix sort** applies a stable counting sort to each digit (or byte), least significant first: 32-bit integers sort in 4 passes over bytes, O(4n), and beat comparison sorts for large integer arrays. GPU sorting libraries (CUB, Thrust) use radix sort to sort billions of keys per second.

### Sorting in practice

- Pass **key functions** rather than comparators where possible (`sorted(items, key=...)`) — keys are computed once per element.
- Comparators must define a consistent total order. Java throws "Comparison method violates its general contract!" when comparators are inconsistent (e.g., subtracting ints that overflow: `return a - b` — use `Integer.compare(a, b)`).
- Sort human-visible text with **locale-aware collation** (ICU, `Intl.Collator`, `ORDER BY name COLLATE "de-DE-x-icu"`), not byte order (`"Zebra" < "apple"` in byte order).
- **Partial sorting**: top-k with a heap (O(n log k)) or **quickselect** (average O(n)) for the k-th element/median — `numpy.partition`, C++ `std::nth_element`.

## External sorting

When data exceeds memory (sorting a 500 GB file with 16 GB of RAM):

1. **Run generation**: read chunks that fit in memory (e.g., 8 GB), sort each, write as sorted runs → ~63 runs.
2. **k-way merge**: merge all runs at once with a heap (Chapter 3), reading each run sequentially with a buffer. With 63 runs and 64 MB buffers, the merge needs ~4 GB of buffers and one pass.

Total I/O: read and write the data twice — sequential I/O, which disks and SSDs handle at full bandwidth. This is how `sort` (GNU coreutils, with `-S` for buffer size and `--parallel`), PostgreSQL (`work_mem` exceeded → "external merge" in `EXPLAIN ANALYZE`), Spark's shuffle, and Hadoop's MapReduce sort.

```text
EXPLAIN ANALYZE SELECT * FROM events ORDER BY created_at;
  Sort Method: external merge  Disk: 1843200kB      ← spilled to disk; raising work_mem or adding an index on created_at avoids it
```

## Searching

| Situation | Method | Cost |
|---|---|---|
| Unsorted, one search | Linear scan | O(n) |
| Unsorted, many searches | Build a hash set/map first | O(n) once, then O(1) |
| Sorted array | Binary search | O(log n) |
| Sorted, unknown length or target near the start | **Exponential (galloping) search**: probe 1, 2, 4, 8... then binary search | O(log i) where i is the target position |
| Uniformly distributed sorted keys | Interpolation search | O(log log n) average |
| Monotonic predicate over integers or reals | Binary search on the answer (Chapter 2) | O(log range × cost of check) |
| Text | Inverted index (Book 06; Book 28) | Proportional to matches |
| Vectors (embeddings) | Approximate nearest neighbour (Chapter 8) | Sublinear |

Python's `bisect` module provides `bisect_left`/`bisect_right` (first position ≥ x / > x), the building blocks for "count elements in range" (`bisect_right(a, hi) - bisect_left(a, lo)`) and maintaining sorted lists.

**Git bisect** is binary search over history: given a good and a bad commit, it finds the first bad commit in log₂(n) tests (~10 tests for 1,000 commits) — a powerful debugging tool (`git bisect run ./test.sh` automates it).

!!! challenge "Checkpoint: sort beyond memory"
    Write an external sort for a file of 100 million integers using at most 100 MB of memory: sort chunks, write runs, then k-way merge them with a heap. You are ready to continue if the output is sorted (check with `sort -n -c`) and you can explain how many passes over the data were needed.

## Recursion

A recursive function solves a problem by solving smaller instances of the same problem. Requirements: a **base case**, progress toward it, and a correct combination step.

Costs and limits:

- Each call uses a stack frame; recursion depth is limited (Python: 1,000 by default; native threads: typically 8 MB main stack on Linux, 512 KB–1 MB for other threads; JVM default thread stack 512 KB–1 MB). A recursive DFS on a 1-million-node path graph overflows.
- Convert to iteration with an explicit stack when depth can be large.
- Tail-call optimization is guaranteed in Scheme and some functional languages, not in Python, Java or JavaScript engines in practice (and only selectively in C/C++/Rust compilers).

**Memoization** caches results of recursive calls with the same arguments, turning exponential recursions into polynomial ones — the bridge to dynamic programming (Chapter 7):

```python
from functools import cache

@cache
def fib(n):
    return n if n < 2 else fib(n - 1) + fib(n - 2)
# fib(90) instantly; without @cache it would take centuries (≈ 9.3 × 10¹⁸ calls)
```

## Backtracking

Backtracking explores a tree of choices, abandoning (pruning) a branch as soon as it cannot lead to a valid solution.

```python
def permutations(items):
    out, cur, used = [], [], [False] * len(items)
    def go():
        if len(cur) == len(items):
            out.append(cur[:]); return
        for i, x in enumerate(items):
            if not used[i]:
                used[i] = True; cur.append(x)
                go()
                cur.pop(); used[i] = False         # undo the choice
    go()
    return out

def subsets_with_sum(nums, target):                 # all subsets summing to target (positive nums)
    nums.sort()
    res, cur = [], []
    def go(start, remaining):
        if remaining == 0:
            res.append(cur[:]); return
        for i in range(start, len(nums)):
            if nums[i] > remaining:
                break                               # prune: sorted, so all later are too big
            cur.append(nums[i])
            go(i + 1, remaining - nums[i])
            cur.pop()
    go(0, target)
    return res
```

The pattern: **choose → explore → unchoose**. Pruning decides practicality: N-queens for n = 12 explores about 856,000 nodes with simple column/diagonal checks instead of 12¹² placements.

Real uses: constraint solvers (Sudoku, scheduling with constraints, register allocation), regex engines with backtracking (and their danger — **catastrophic backtracking** / ReDoS: `^(a+)+$` on `"aaaaaaaaaaaaaaaaaaaaaaaaaaaa!"` takes exponential time; Cloudflare's 2019 global outage was caused by a regex with catastrophic backtracking; use linear-time engines like RE2/Rust `regex` for untrusted input), SAT solvers (DPLL/CDCL — backtracking with clause learning), and game search (minimax with alpha–beta pruning).

## What comes next

Backtracking explores every option; many problems have overlapping subproblems that make that wasteful. Chapter 7 covers dynamic programming, which computes each subproblem once, and greedy algorithms, which never look back.

!!! summary "Chapter summary"
    - Comparison sorts need Ω(n log n); real libraries use hybrids: Timsort/Powersort (stable, exploits runs) and introsort/pdqsort (fast, unstable, adversary-resistant).
    - Merge sort's sequential merging underlies external sorting, LSM compaction and shuffles; quicksort needs good pivots and three-way partitioning.
    - Stability enables multi-key sorts; always add unique tiebreakers in SQL and APIs; use key functions and consistent comparators; collate human text by locale.
    - Counting and radix sorts beat comparison sorts on integer keys; quickselect and heaps solve partial sorting.
    - External sorting = sorted runs + k-way merge with sequential I/O (PostgreSQL "external merge").
    - Binary, exponential and interpolation search; `bisect`; git bisect.
    - Recursion needs depth awareness; memoization makes exponential recursions polynomial; backtracking with pruning explores choices — beware catastrophic regex backtracking.

!!! exercise "Exercises"
    1. Benchmark your language's sort on random, sorted, reverse-sorted, and "sorted with 1% random swaps" arrays of 10 million integers; explain the differences.
    2. Implement LSD radix sort for 32-bit unsigned integers and compare its speed with the built-in sort for 10⁷ elements.
    3. Write an external sort for a 10 GB file of random 64-bit integers using at most 512 MB of memory.
    4. Use `git bisect run` to find the commit that introduced a failing test in a repository with at least 200 commits.
    5. Time the regex `^(a+)+$` against strings of 20–30 `a`s followed by `!` in Python's `re` and in a linear-time engine (Go `regexp` or Rust `regex`).

!!! quiz "Quiz"
    1. Why does quicksort have O(n²) worst case, and how do libraries avoid it?
    2. Why is merge sort preferred for linked lists and external sorting?
    3. When can radix sort beat comparison sorts?
    4. Why does stability matter when sorting by multiple keys?
    5. How would you find the first bad commit among 1,000 commits, and how many tests does it take?
