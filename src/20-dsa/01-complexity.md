# Complexity Analysis and the Cost Model of Real Machines

## Where we are

Books 16–19 explained the machine, the OS, the shell and the network. This book covers the other foundation of computer science: algorithms and data structures, meaning how to organise data so that the operations you need are fast. Book 00, Chapter 12 introduced Big-O and the basic structures, and Book 15C, Chapter 3 drilled interview patterns. This book goes deeper and connects each structure to real systems (databases, caches, schedulers). It starts with how to measure cost, including the constant factors that Book 16 showed are decided by caches.

How this book is built:

- Chapter 1: complexity analysis and the cost model of real machines.
- Chapter 2: arrays, strings and hash tables.
- Chapter 3: linked lists, stacks, queues, deques and heaps.
- Chapter 4: trees (BSTs, balanced trees, B-trees, tries, segment trees).
- Chapter 5: graphs and graph algorithms.
- Chapter 6: sorting, searching, recursion and backtracking.
- Chapter 7: dynamic programming and greedy algorithms.
- Chapter 8: probabilistic and systems data structures.

Ideas this chapter uses:

- **Big-O notation**: an upper bound on how cost grows with input size, ignoring constants (Book 00, Chapter 12).
- **Logarithm**: log₂ n is how many times n can be halved before reaching 1; log₂ of 1 million is about 20.
- **Cache miss**: an access that must go to slower memory, costing about 100 ns (Book 16, Chapter 4).

## The problem

A feature works with 1,000 test records and times out in production with 2 million. A nightly job that took 4 minutes takes 9 hours a year later. In almost every case, the code did something whose cost grew faster than the data — a nested loop over two lists, a linear search inside a loop, a string built by repeated concatenation. Complexity analysis predicts this before it happens. Hardware knowledge (Book 16) explains why two algorithms with the same complexity can differ by 10–50×.

## First principle: count how the number of basic operations grows with input size, then check the constant factors against the memory hierarchy

**Asymptotic notation** describes growth, ignoring constant factors and lower-order terms:

| Notation | Meaning | Example |
|---|---|---|
| O(f(n)) | Upper bound: grows **at most** as fast as f | Linear search is O(n) |
| Ω(f(n)) | Lower bound: grows **at least** as fast as f | Any comparison sort is Ω(n log n) |
| Θ(f(n)) | Tight bound: both | Merge sort is Θ(n log n) |

In everyday engineering, "O(n)" is used loosely to mean the tight bound for the case being discussed.

## The growth table that matters

Assume a simple operation takes about 1 nanosecond (realistic for a tight loop over data in cache):

| n | log n | n | n log n | n² | 2ⁿ |
|---|---|---|---|---|---|
| 1,000 | 10 ns | 1 µs | 10 µs | 1 ms | — |
| 1,000,000 | 20 ns | 1 ms | 20 ms | **17 minutes** | — |
| 1,000,000,000 | 30 ns | 1 s | 30 s | **32 years** | — |
| 40 | | | | | 18 minutes |
| 60 | | | | | 36 years |

Practical limits (operations per second ≈ 10⁸–10⁹ for simple loops in compiled languages, 10⁷–10⁸ in Python):

| n up to | Acceptable complexity for ~1 s |
|---|---|
| 10–12 | O(n!) — permutations |
| 20–25 | O(2ⁿ) — subsets |
| 500 | O(n³) |
| 5,000–10,000 | O(n²) |
| 10⁶–10⁷ | O(n log n) |
| 10⁸ and more | O(n), O(log n), O(1) |

## Analysing code

Rules:

1. Sequential blocks add: O(a) + O(b) = O(max(a, b)).
2. Nested loops multiply.
3. A loop that halves (or doubles) its variable runs O(log n) times.
4. Recursion: write a **recurrence** and solve it.
5. Count the cost of **library calls** inside loops — they are not free.

```python
def has_duplicate_pair_sum(nums, target):      # O(n²): nested loops
    for i in range(len(nums)):
        for j in range(i + 1, len(nums)):
            if nums[i] + nums[j] == target:
                return True
    return False

def has_pair_sum(nums, target):                # O(n) expected: one pass with a hash set
    seen = set()
    for x in nums:
        if target - x in seen:
            return True
        seen.add(x)
    return False
```

The hidden-cost examples that cause real incidents:

```python
# O(n²): `in` on a list is a linear scan
active_ids = [u.id for u in active_users]           # 100,000 items
for order in orders:                                 # 1,000,000 items
    if order.user_id in active_ids: ...              # 10¹¹ comparisons
# Fix: active_ids = set(...)  → O(1) expected per lookup, total O(n + m)

# O(n²): building a string by repeated concatenation in some languages/contexts
s = ""
for line in lines:            # CPython often optimizes this in place, but Java String +=,
    s += line                 # JavaScript in some engines, and immutable strings generally copy each time
# Fix: "".join(lines)  /  StringBuilder

# O(n²): removing from the front of an array-backed list
while queue:
    item = queue.pop(0)       # shifts every remaining element
# Fix: collections.deque and popleft() → O(1)

# O(n·m) database version: one query per item (the N+1 problem, Book 05)
for order in orders:
    customer = db.query("SELECT * FROM customers WHERE id = %s", order.customer_id)
```

## Recurrences and the master theorem

Divide-and-conquer algorithms have recurrences of the form T(n) = a·T(n/b) + f(n): a subproblems of size n/b, plus f(n) work to split and combine.

| Algorithm | Recurrence | Solution |
|---|---|---|
| Binary search | T(n) = T(n/2) + O(1) | O(log n) |
| Merge sort | T(n) = 2T(n/2) + O(n) | O(n log n) |
| Tree traversal | T(n) = 2T(n/2) + O(1) | O(n) |
| Karatsuba multiplication | T(n) = 3T(n/2) + O(n) | O(n^1.585) |
| Naive recursive Fibonacci | T(n) = T(n−1) + T(n−2) + O(1) | O(φⁿ) ≈ O(1.618ⁿ) |

The **master theorem** compares f(n) with n^(log_b a): if f is smaller, the leaves dominate (T = Θ(n^(log_b a))); if equal, every level costs the same and T = Θ(n^(log_b a) · log n); if larger (and regular), the root dominates (T = Θ(f(n))). Merge sort: a = 2, b = 2, n^(log₂2) = n = f(n) → Θ(n log n).

!!! challenge "Checkpoint: analyse three snippets"
    Write the time complexity of: a loop where `i` doubles until it reaches n; two nested loops where the inner runs from `i` to n; and a recursive function `f(n) = 2 f(n/2) + O(n)`. Then time each for n = 10³, 10⁴, 10⁵, 10⁶. You are ready to continue if the measured growth matches your answers (O(log n), O(n²), O(n log n)).

## Best, worst, average, expected and amortized

| Kind | Meaning | Example |
|---|---|---|
| Worst case | Maximum over all inputs of size n | Quicksort with bad pivots: O(n²) |
| Average case | Expected over a distribution of inputs | Quicksort on random input: O(n log n) |
| Expected (randomized) | Expected over the algorithm's own random choices, for **any** input | Quicksort with random pivots: O(n log n) expected for every input |
| Amortized | Average per operation over a worst-case **sequence** of operations | Dynamic array append: O(1) amortized |

### Amortized analysis: the dynamic array

A dynamic array (Python `list`, Java `ArrayList`, C++ `vector`, Go slices) doubles its capacity when full. Most appends cost 1; occasionally one costs n (copying everything). Over n appends starting empty, the copies total 1 + 2 + 4 + ... + n < 2n, so **n appends cost less than 3n operations**: O(1) amortized each.

Amortized ≠ every operation is fast: the occasional O(n) copy can cause a latency spike (a 1 GB vector reallocating). Systems with strict latency requirements pre-size (`reserve`, `new ArrayList<>(capacity)`) or use structures without large resizes.

Growth factor matters: CPython grows lists by about 1.125× plus a constant, Java `ArrayList` by 1.5×, GCC's `std::vector` by 2×. Any factor > 1 gives O(1) amortized; smaller factors waste less memory but copy more often.

## Space complexity

Count extra memory beyond the input: O(1) in-place, O(n) for a copy or hash set, O(log n) for recursion depth in balanced divide-and-conquer, O(n) recursion depth for a naive recursion on a list (and a stack overflow for large n — Python's default recursion limit is 1,000).

Real memory per element is much larger than the abstract "one unit":

| Structure (64-bit) | Approximate bytes per element |
|---|---|
| C `int32_t` array | 4 |
| Java `int[]` | 4 |
| Java `ArrayList<Integer>` | 4–8 (reference) + 16 (Integer object) ≈ 20–24 |
| Python `list` of small ints | 8 (pointer) + 28 (int object, unless cached −5..256) ≈ 36 |
| Python `dict` entry | ~50–100 including key and value objects |
| Java `HashMap<Long, Long>` entry | ~80 (entry + two boxed Longs) |

100 million `long` values: 800 MB as a primitive array; about 8 GB in a `HashMap<Long, Long>`. Choosing primitive arrays or specialized collections (Eclipse Collections, fastutil, NumPy arrays, Go slices of structs) is often the difference between fitting in memory and not.

## When constants matter more than complexity

The RAM model (every memory access costs 1) is wrong by up to two orders of magnitude on real hardware (Book 16, Chapter 4):

| Access | Approximate cost |
|---|---|
| L1 cache hit | ~1 ns |
| L2 | ~4 ns |
| L3 | ~15–40 ns |
| Main memory (cache miss) | ~80–100 ns |
| Branch misprediction | ~5 ns (15–20 cycles) |

Consequences:

- **Arrays beat linked lists** for iteration by 10× or more even though both are O(n): arrays are contiguous and prefetched; list nodes are scattered and each step is a potential cache miss.
- **Binary search on a sorted array** of 10⁸ elements does ~27 steps, but nearly all are cache misses (~2.5 µs). A **B-tree** or Eytzinger (BFS-ordered) layout with wider nodes does fewer misses and runs 2–4× faster.
- **Linear search** beats binary search for small arrays (under ~64–128 elements): no branch mispredictions, SIMD-friendly.
- **Open-addressing hash tables** (contiguous slots) beat chained tables (pointer per entry) — why modern hash maps (Google's Swiss tables / Abseil `flat_hash_map`, Rust's `HashMap`, Python's `dict`) use open addressing.
- **Sorting with fewer comparisons** is not automatically faster; branch-friendly and cache-friendly algorithms (pdqsort, radix sort for integers) win in practice.

Big-O tells you which algorithms are viable at scale; measurement on real data tells you which viable one is fastest.

## Measuring correctly

```python
import timeit, random
data = list(range(1_000_000))
lookup_list, lookup_set = data, set(data)
probes = [random.randrange(2_000_000) for _ in range(1_000)]

print(timeit.timeit(lambda: [p in lookup_list for p in probes], number=1))
print(timeit.timeit(lambda: [p in lookup_set for p in probes], number=1))
```

```text
5.83      ← seconds for 1,000 probes into a list (O(n) each)
0.00006   ← seconds for 1,000 probes into a set (O(1) each)
```

Good benchmarks: use realistic sizes (including the largest expected), repeat and report the minimum or median, warm up JIT runtimes (JMH for Java, `benchmark` crates for Rust), prevent the compiler from removing unused work, and **plot time against n** on a log-log scale — the slope reveals the exponent (slope 1 = linear, 2 = quadratic).

## Lower bounds

Some limits are provable:

- **Comparison sorting** needs Ω(n log n) comparisons: there are n! possible orders, each comparison gives one bit, and log₂(n!) ≈ n log₂ n. Non-comparison sorts (counting, radix) escape this bound by using the key's structure.
- **Searching an unsorted array** needs Ω(n): any unexamined element could be the answer.
- Many problems (traveling salesman, SAT, graph colouring, knapsack in general) are **NP-hard**: no known polynomial-time algorithm. In practice you use exact algorithms on small inputs, approximation algorithms with guarantees, heuristics (greedy, local search), or solvers (OR-Tools, SAT/MIP solvers) that handle large real-world instances well.

## What comes next

With a way to measure cost, the next step is the most used structures: arrays (contiguous memory) and hash tables (turning keys into array positions). Chapter 2 covers both and their real-world costs.

!!! summary "Chapter summary"
    - Big-O describes growth; n² at a million elements takes minutes, 2ⁿ is hopeless beyond ~40.
    - Analyse loops, recursion (master theorem) and hidden costs: list membership, front removal, string concatenation, N+1 queries.
    - Distinguish worst, average, expected and amortized costs; dynamic array appends are O(1) amortized with occasional O(n) copies.
    - Real memory per element in managed languages is 5–20× the raw data size.
    - Cache misses, branch mispredictions and contiguity change constants by 10–100×: arrays over lists, open addressing, B-trees over binary trees, linear search for tiny arrays.
    - Measure with realistic sizes and plot on log-log axes; know lower bounds and what to do about NP-hard problems.

!!! exercise "Exercises"
    1. Find and fix three hidden O(n²) patterns in a codebase you know (list membership in loops, `pop(0)`, query per item).
    2. Time Python list vs set membership for n = 10³ … 10⁷ and plot on log-log axes; read off the slopes.
    3. Solve T(n) = 4T(n/2) + n and T(n) = 2T(n/2) + n² with the master theorem; verify with a small program counting operations.
    4. Measure the memory of 10 million integers in a Python list, `array('q')`, and a NumPy array (`sys.getsizeof`, `tracemalloc`).
    5. Implement linear and binary search over sorted int arrays in C, Rust or Java, and find the array size at which binary search becomes faster on your machine.

!!! quiz "Quiz"
    1. A dynamic array doubles its capacity when full. Why is appending amortised O(1) even though some appends copy everything?
    2. Solve `T(n) = 3T(n/2) + O(n)` with the master theorem.
    3. Algorithm A is O(n log n) with a large constant; B is O(n²) with a tiny constant. For which n might B be faster, and how do real libraries use this?
    4. Why is binary search on a 1-billion-element sorted array of 8-byte keys slower than log₂(10⁹) ≈ 30 cache hits would suggest?
    5. What is the space complexity of recursive DFS on a path-shaped graph of n nodes, and what can go wrong?
