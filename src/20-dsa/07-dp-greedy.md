# Dynamic Programming and Greedy Algorithms

## Where we are

Chapter 6 covered exhaustive search with backtracking. This chapter covers two ways to avoid exhaustive search: dynamic programming, which reuses solutions to overlapping subproblems (with worked examples: coin change, knapsack, edit distance and others), and greedy algorithms, which make the locally best choice and are correct only when a proof shows it.

Ideas this chapter uses:

- **Recurrence**: defining a solution in terms of solutions to smaller inputs (Chapter 1).
- **Memoisation**: caching function results by their arguments.
- **Optimal substructure**: an optimal solution built from optimal solutions to subproblems.

## The problem

`git diff` finds the smallest set of line changes between two files. A spell checker suggests "receive" for "recieve". A billing system splits a payment into the fewest coins or vouchers. A scheduler fits the most valuable jobs into a server's capacity. A text editor breaks paragraphs into lines that look even. All are optimization problems with an exponential number of candidate answers; dynamic programming and greedy algorithms find the best one efficiently when the problem has the right structure.

## First principle: if an optimal solution is built from optimal solutions to overlapping subproblems, compute each subproblem once and reuse it

Two properties make dynamic programming (DP) work:

1. **Optimal substructure**: the best answer can be assembled from best answers to smaller subproblems.
2. **Overlapping subproblems**: the same subproblems recur many times in a naive recursion.

DP stores subproblem answers (in a cache or table), turning exponential recursion into polynomial time: time ≈ number of states × work per state.

## The method in five steps

1. **Define the state**: what does `dp[i]` (or `dp[i][j]`) mean, in words?
2. **Write the transition**: how is a state computed from smaller states?
3. **Base cases**.
4. **Order of computation**: smaller states first (bottom-up), or recursion with memoization (top-down).
5. **Answer location**, and optionally **reconstruct** the choices.

## Example 1: coin change (fewest coins)

Given coin values and an amount, find the minimum number of coins.

- State: `dp[a]` = fewest coins that make amount `a`.
- Transition: `dp[a] = 1 + min(dp[a − c])` over coins `c ≤ a`.
- Base: `dp[0] = 0`.

```python
def min_coins(coins, amount):
    INF = float("inf")
    dp = [0] + [INF] * amount
    choice = [None] * (amount + 1)
    for a in range(1, amount + 1):
        for c in coins:
            if c <= a and dp[a - c] + 1 < dp[a]:
                dp[a], choice[a] = dp[a - c] + 1, c
    if dp[amount] == INF:
        return None
    used, a = [], amount
    while a:                                   # reconstruct the coins used
        used.append(choice[a]); a -= choice[a]
    return used

min_coins([1, 3, 4], 6)    # [3, 3]   (greedy "largest first" would give 4+1+1 = 3 coins)
```

O(amount × coins) time. This example also shows why **greedy fails** in general: always taking the largest coin works for standard currency systems (1, 2, 5, 10, ...) but not for arbitrary ones.

## Example 2: 0/1 knapsack (resource allocation)

Choose items with weights and values to maximize value within capacity W — e.g., choose batch jobs (value = priority, weight = GPU-hours) to fit a night's capacity.

```python
def knapsack(items, W):                        # items: [(weight, value)]
    dp = [0] * (W + 1)                         # dp[w] = best value with capacity w
    for wt, val in items:
        for w in range(W, wt - 1, -1):         # iterate down so each item is used at most once
            dp[w] = max(dp[w], dp[w - wt] + val)
    return dp[W]

knapsack([(3, 40), (4, 50), (2, 30), (5, 70)], 9)   # 120  (weights 4 + 5, or 2 + 3 + 4)
```

O(n × W) — **pseudo-polynomial**: polynomial in the numeric value W, exponential in its number of bits. With W in the billions (bytes, cents), scale the units down, use a value-indexed DP, branch-and-bound, or an integer programming solver.

!!! challenge "Checkpoint: edit distance by hand"
    Fill in the edit-distance table for "kitten" → "sitting" on paper, then implement it with O(min(m, n)) memory. You are ready to continue if both give 3 and you can reconstruct the operations (two substitutions and one insertion) from the full table.

## Example 3: edit distance (Levenshtein)

Minimum insertions, deletions and substitutions to turn string a into b.

- State: `dp[i][j]` = distance between `a[:i]` and `b[:j]`.
- Transition: if `a[i−1] == b[j−1]`, `dp[i][j] = dp[i−1][j−1]`; else `1 + min(dp[i−1][j]` (delete), `dp[i][j−1]` (insert), `dp[i−1][j−1]` (substitute)`)`.

```python
def edit_distance(a, b):
    prev = list(range(len(b) + 1))             # row for i = 0
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            if a[i - 1] == b[j - 1]:
                cur[j] = prev[j - 1]
            else:
                cur[j] = 1 + min(prev[j], cur[j - 1], prev[j - 1])
        prev = cur
    return prev[-1]

edit_distance("recieve", "receive")   # 2   (two substitutions: i→e, e→i)
edit_distance("kitten", "sitting")    # 3
```

O(n × m) time, O(min(n, m)) memory with two rows. Uses: spell correction (with candidate generation by index, then ranking), fuzzy matching of names and addresses in data cleaning, DNA alignment (Needleman–Wunsch and Smith–Waterman are this DP with scoring), and diffing (Myers' algorithm finds the shortest edit script faster when differences are small).

## Example 4: longest common subsequence and diff

LCS has the same table shape: `dp[i][j] = dp[i−1][j−1] + 1` if characters (or **lines**) match, else `max(dp[i−1][j], dp[i][j−1])`. Lines not in the LCS are the deletions and insertions shown by `diff`. Git uses Myers' algorithm by default, plus `--patience` and `--histogram` variants that align unique lines first and produce more readable diffs for code.

## Example 5: longest increasing subsequence in O(n log n)

```python
from bisect import bisect_left

def lis_length(a):
    tails = []                     # tails[k] = smallest tail of an increasing subsequence of length k+1
    for x in a:
        i = bisect_left(tails, x)
        if i == len(tails): tails.append(x)
        else: tails[i] = x
    return len(tails)

lis_length([10, 9, 2, 5, 3, 7, 101, 18])   # 4  (2, 3, 7, 18)
```

The straightforward DP is O(n²); this version combines DP with binary search. Patience diff and some version-control merge tools use LIS internally.

## Common DP shapes

| Shape | State | Examples |
|---|---|---|
| Linear | `dp[i]` over a prefix | Climbing stairs, house robber, maximum subarray (Kadane), word break |
| Two sequences | `dp[i][j]` over two prefixes | Edit distance, LCS, regex/wildcard matching, sequence alignment |
| Knapsack | `dp[i][capacity]` | Subset sum, partition, budget allocation, coin change |
| Intervals | `dp[l][r]` over a substring/range | Matrix-chain multiplication (and **query join ordering** in databases), optimal BST, burst balloons, palindrome partitioning |
| Grid | `dp[r][c]` | Paths with obstacles, minimum path sum, seam carving in images |
| Trees | `dp[node][state]` from children | Maximum independent set on a tree, tree diameter, team selection in org charts |
| Bitmask | `dp[mask][i]` over subsets | Traveling salesman for n ≤ ~20 (Held–Karp O(2ⁿ n²)), assignment with small n |
| Digit DP | `dp[position][tight][...]` | Count numbers in a range with digit properties |
| DP over a DAG | Process in topological order | Longest/shortest paths in DAGs, critical path scheduling |

**Kadane's algorithm** (maximum subarray sum) is DP with O(1) state:

```python
def max_subarray(a):
    best = cur = a[0]
    for x in a[1:]:
        cur = max(x, cur + x)      # extend the current run or start fresh at x
        best = max(best, cur)
    return best
# max_subarray([-2, 1, -3, 4, -1, 2, 1, -5, 4]) == 6  (4, -1, 2, 1)
```

## DP in real systems

| System | DP problem |
|---|---|
| Database query optimizers | Choose the cheapest join order: System R–style DP over subsets of tables (PostgreSQL uses exhaustive DP up to `geqo_threshold` = 12 tables, then a genetic algorithm) |
| TeX and modern line breakers | Knuth–Plass optimal paragraph line breaking minimizes total "badness" across all lines |
| Speech recognition, decoding | Viterbi algorithm: most likely hidden state sequence in a hidden Markov model; also used in decoding convolutional codes in mobile networks |
| Bioinformatics | Alignment (BLAST heuristics on top), RNA folding |
| Image processing | Seam carving (content-aware resizing) |
| Compilers | Instruction selection by tree tiling, optimal code generation for expression trees |
| Reinforcement learning | Bellman equations, value iteration |
| Finance | Option pricing on binomial trees |

## Top-down vs bottom-up

| Top-down (memoized recursion) | Bottom-up (tabulation) |
|---|---|
| Written like the recurrence; computes only reachable states | Explicit order; no recursion limits |
| Recursion depth limits; cache overhead (hashing tuples) | Easier to reduce memory (keep only needed rows) |
| Good for sparse state spaces | Good for dense tables, and fast inner loops |

## Greedy algorithms

A greedy algorithm makes the locally best choice at each step and never reconsiders. When correct, it is simpler and faster than DP. Correctness must be **proved**, usually with an **exchange argument** (any optimal solution can be transformed into the greedy one without getting worse) — many plausible greedy rules are wrong (coin change above).

### Interval scheduling

Choose the maximum number of non-overlapping meetings: sort by **end time** and take each meeting that starts after the last chosen one ends.

```python
def max_meetings(meetings):                    # [(start, end)]
    count, last_end = 0, float("-inf")
    for s, e in sorted(meetings, key=lambda m: m[1]):
        if s >= last_end:
            count, last_end = count + 1, e
    return count
```

Exchange argument: the meeting ending earliest leaves the most room for the rest, so some optimal solution includes it. Sorting by start time or by duration is wrong — counterexamples are easy to build.

Related: **minimum number of rooms** for all meetings = maximum overlap (sort start and end events, sweep with a counter, or use a min-heap of end times). The same sweep computes peak concurrent sessions, maximum simultaneous connections from logs, or the number of servers needed for a job schedule.

### Other greedy algorithms you rely on

| Algorithm | Greedy choice | Where |
|---|---|---|
| **Huffman coding** | Repeatedly merge the two least frequent symbols | DEFLATE (gzip, zlib, PNG), JPEG; optimal prefix code for known frequencies |
| Dijkstra, Prim, Kruskal | Closest vertex / cheapest edge | Chapter 5 |
| Fractional knapsack | Highest value per weight first | Allocation when items can be split |
| Scheduling by deadline (EDF) | Earliest deadline first | Real-time schedulers; Linux `SCHED_DEADLINE` |
| Shortest job first | Shortest job next minimizes average wait | Batch scheduling (with starvation risk) |
| Activity selection, jump game, gas station | Local feasibility checks | Many interview-style problems |
| Set cover approximation | Choose the set covering the most uncovered elements | Within ln(n) of optimal; test suite minimization, sensor placement |
| Bin packing (first-fit decreasing) | Largest item into the first bin that fits | Within ~22% of optimal; container placement, VM consolidation (Kubernetes schedulers use scoring heuristics in this spirit) |

Huffman coding in a few lines:

```python
import heapq
from collections import Counter

def huffman_codes(text):
    heap = [(f, i, ch) for i, (ch, f) in enumerate(Counter(text).items())]
    heapq.heapify(heap)
    if len(heap) == 1:                          # single distinct symbol: give it code "0"
        return {heap[0][2]: "0"}
    next_id = len(heap)
    while len(heap) > 1:
        f1, _, a = heapq.heappop(heap)
        f2, _, b = heapq.heappop(heap)
        heapq.heappush(heap, (f1 + f2, next_id, (a, b))); next_id += 1
    codes = {}
    def walk(node, prefix):
        if isinstance(node, tuple):
            walk(node[0], prefix + "0"); walk(node[1], prefix + "1")
        else:
            codes[node] = prefix
    walk(heap[0][2], "")
    return codes

huffman_codes("abracadabra")   # 'a' gets a 1-bit code; rarer letters get 3 bits: 23 bits total vs 88 in ASCII
```

## When neither applies exactly

Many real optimization problems (vehicle routing, timetabling, bin packing at scale, cloud instance selection) are NP-hard. Practical approaches:

- **Approximation algorithms** with guarantees (greedy set cover, Christofides for metric TSP within 1.5×).
- **Heuristics and metaheuristics**: local search, simulated annealing, genetic algorithms, large neighbourhood search.
- **Solvers**: integer linear programming (OR-Tools, Gurobi, HiGHS, CBC), constraint programming (OR-Tools CP-SAT), SAT/SMT solvers (Z3). Modelling the problem and handing it to a solver usually beats a hand-written algorithm.

## What comes next

Some problems do not need exact answers: counting distinct users, checking membership in a huge set or finding frequent items. Chapter 8 covers probabilistic structures (Bloom filters, HyperLogLog, Count-Min Sketch) and other structures used inside real systems.

!!! summary "Chapter summary"
    - DP applies when optimal solutions are built from overlapping optimal subproblems: define the state, transition, base cases, order and answer.
    - Classic DPs: coin change, knapsack (pseudo-polynomial), edit distance, LCS/diff, LIS in O(n log n), Kadane, interval, grid, tree, bitmask and DAG DPs.
    - DP is inside query optimizers, line breakers, Viterbi decoders, alignment tools and seam carving.
    - Greedy algorithms choose locally and need proof (exchange arguments): interval scheduling by end time, Huffman coding, EDF, MST, Dijkstra.
    - For NP-hard problems, use approximations, heuristics or solvers.

!!! exercise "Exercises"
    1. Extend `edit_distance` to return the actual sequence of operations, and use it to show differences between two short strings.
    2. Implement line-based LCS diff for two text files and compare its output with `diff` and `git diff --patience`.
    3. Find a coin system where greedy fails for some amount, and write a program that finds the smallest counterexample for any given coin set.
    4. Compute the minimum number of servers needed to run a set of jobs with start and end times, and the peak concurrency from an access log.
    5. Model a small timetabling problem (5 teachers, 10 classes, 3 rooms, 8 periods) with OR-Tools CP-SAT and solve it.

!!! quiz "Quiz"
    1. Why does greedy coin change fail for coins {1, 3, 4} and amount 6?
    2. What are the time and space complexity of 0/1 knapsack with n items and capacity W, and why is it called pseudo-polynomial?
    3. Write the recurrence for the longest common subsequence of strings a and b.
    4. How do you prove a greedy algorithm correct?
    5. How would you schedule the maximum number of non-overlapping meetings?
