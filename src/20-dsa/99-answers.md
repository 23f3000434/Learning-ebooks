# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## Complexity Analysis and the Cost Model of Real Machines

**Checkpoint.** Timings that grow 10×, 100× or 13× per 10× step point to O(n), O(n²) and O(n log n).

1. Copies happen at sizes 1, 2, 4, … , n, totalling less than 2n copies over n appends, so the average cost per append is constant.
2. a = 3, b = 2, log₂3 ≈ 1.585 > 1, so T(n) = O(n^1.585).
3. For small n (often up to about 16–32 elements). Library sorts switch to insertion sort for small subarrays.
4. The early steps jump far apart in an 8 GB array, so nearly every step is a cache miss and also a TLB miss; each costs about 100 ns, not 1 ns.
5. O(n) stack depth; recursion can overflow the call stack for large n. Use an explicit stack.

## Arrays, Strings and Hash Tables

**Checkpoint.** Without tombstones, a deletion would break the probe chain and hide keys inserted after a collision.

1. When many keys collide into the same buckets. Hash-flooding attacks send crafted keys that collide; randomised (seeded) hash functions such as SipHash prevent it.
2. Strings are immutable, so each concatenation may copy the whole string. Collect parts in a list and `''.join()` them (CPython sometimes optimises in place, but do not rely on it).
3. Entries are stored in one array, so probes hit nearby memory (cache-friendly), while chaining follows pointers to scattered nodes.
4. 10⁹ bits ≈ 125 MB. Useful for fast membership and set operations on dense integer IDs (bitmap indexes, deduplication).
5. Use a key made from character counts (26 counts for lowercase letters) or the sorted string, and group in a hash map; counts give O(length) per string.

## Linked Lists, Stacks, Queues, Deques and Heaps

**Checkpoint.** The map gives O(1) lookup of a node; the list gives O(1) move-to-front and removal of the oldest.

1. Bottom-up heapify does most work on the many nodes near the bottom, whose sift-down distance is small; the total sum is O(n).
2. Keep a min-heap of size k; replace the minimum when a larger item arrives. O(n log k).
3. `ArrayDeque` uses a contiguous circular array: fewer allocations, better cache behaviour and less memory than a node per element.
4. Head and tail indices advance modulo the capacity; enqueue writes at the tail and dequeue reads at the head.
5. Two heaps: a max-heap for the lower half and a min-heap for the upper half, kept balanced; the median is at one or both tops. O(log n) per insert.

## Trees: Binary Search Trees, Balanced Trees, B-Trees, Tries and Segment Trees

**Checkpoint.** About 1,000 entries per page at 70% fill gives fan-out about 700; 700³ ≈ 343 million, 700⁴ ≫ 1 billion.

1. It degenerates into a linked list with O(n) operations. Balanced trees rotate nodes on insert and delete to keep height O(log n).
2. High fan-out gives very few levels, so few page reads per lookup; binary trees would need about 30 levels, each a separate random disk read.
3. Range scans walk the leaf chain sequentially without going back up the tree.
4. Autocomplete or longest-prefix matching (IP routing tables, Book 19, Chapter 2), where you need all keys with a given prefix.
5. Range queries with point updates in O(log n) each; a prefix-sum array needs O(n) to update.

## Graphs and Graph Algorithms

**Checkpoint.** Nodes that never reach in-degree zero are exactly those in or behind a cycle.

1. It finalises a node when first removed from the heap, assuming no later path can be shorter; a negative edge can make a later path shorter.
2. O((V + E) log V). For dense graphs (E close to V²), an O(V²) array-based version is faster.
3. Each node points towards a root representing its set; `find` follows to the root (compressing the path), and two nodes are connected if their roots match. Nearly O(1) amortised (inverse Ackermann).
4. For dense graphs or when O(1) edge lookup matters, and V is small enough for V² memory.
5. 0-1 BFS with a deque: push 0-cost neighbours to the front and 1-cost neighbours to the back; O(V + E).

## Sorting, Searching, Recursion and Backtracking

**Checkpoint.** One pass to create runs and one merge pass, if the number of runs is small enough to merge at once.

1. Bad pivots (for example on sorted input with a first-element pivot) make unbalanced partitions. Libraries use median-of-three or random pivots and fall back to heapsort (introsort, pdqsort).
2. It accesses data sequentially, needs no random access, and is stable.
3. For fixed-size integer or string keys: O(n · key length) without comparisons, often faster for large n of integers.
4. Sorting by the secondary key and then stably by the primary key gives a correct multi-key order.
5. Binary search (`git bisect`): about log₂ 1000 ≈ 10 tests.

## Dynamic Programming and Greedy Algorithms

**Checkpoint.** Each cell is the minimum of delete, insert or substitute (cost 0 if characters match) from neighbouring cells.

1. Greedy picks 4 + 1 + 1 (3 coins), while 3 + 3 (2 coins) is optimal.
2. O(nW) time and O(W) space with a 1D table; it is polynomial in the value W, which is exponential in the number of bits used to write W.
3. `L(i, j) = L(i−1, j−1) + 1` if `a[i] = b[j]`, else `max(L(i−1, j), L(i, j−1))`, with `L(0, ·) = L(·, 0) = 0`.
4. An exchange argument: show any optimal solution can be changed step by step into the greedy one without getting worse (or that greedy "stays ahead" at every step).
5. Sort by end time and repeatedly pick the meeting that ends earliest among those starting after the last chosen one.

## Probabilistic and Systems Data Structures

**Checkpoint.** m = −n ln p / (ln 2)² ≈ 9.6 bits per key (about 958 million bits ≈ 120 MB for 100 million keys); k = (m/n) ln 2 ≈ 7.

1. All k bits for a present key are set, so a "no" (some bit unset) is certain; other keys may have set all k bits for an absent key, giving false positives.
2. Each SSTable has a Bloom filter of its keys; a lookup checks the filter first and skips files that definitely do not contain the key.
3. In a uniform hash, the longest run of leading zeros indicates how many distinct values were seen; averaging this across many registers (buckets) reduces the error.
4. It is simpler to implement, supports range queries, and allows concurrent updates more easily, with expected O(log n) operations.
5. Clearing a bit could remove other keys that share it. Counting Bloom filters (counters instead of bits) or cuckoo filters support deletion.
