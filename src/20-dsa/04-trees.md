# Trees: Binary Search Trees, Balanced Trees, B-Trees, Tries and Segment Trees

## Where we are

Chapter 3 covered restricted access. This chapter covers trees, which split the search space at each node: binary search trees and their failure when unbalanced, balanced trees (AVL, red-black), B-trees and B+ trees (the structure behind database indexes from Book 05, Chapter 5 and Book 21, Chapter 2), a preview of LSM trees, tries for prefixes, and segment and Fenwick trees for range queries.

Ideas this chapter uses:

- **Binary search**: halving a sorted range each step (Book 00, Chapter 12).
- **Recursion**: a function defined in terms of itself on a smaller input (Chapter 6).
- **Page**: the unit of disk and memory I/O, often 4–16 KB (Book 16, Chapter 7; Book 17, Chapter 4).

## The problem

Every database index, file system directory, in-memory sorted map, autocomplete box, IP routing table, and the DOM in a browser is a tree. The choice of tree decides whether a lookup touches 3 disk pages or 30, whether a range query is a scan or a seek, and whether an autocomplete costs microseconds or milliseconds.

## First principle: a tree splits the search space at each node, so a balanced tree with fan-out b reaches any of n keys in log_b(n) steps

## Tree vocabulary and traversals

A tree has a root, nodes with children, leaves without children, and a **height** (longest root-to-leaf path). A binary tree has at most two children per node.

```python
class TreeNode:
    def __init__(self, val, left=None, right=None):
        self.val, self.left, self.right = val, left, right

def inorder(n):            # left, node, right → sorted order for a BST
    if n:
        yield from inorder(n.left); yield n.val; yield from inorder(n.right)

def preorder(n):           # node, left, right → copy/serialize a tree
    if n:
        yield n.val; yield from preorder(n.left); yield from preorder(n.right)

def postorder(n):          # left, right, node → delete/free, evaluate expression trees
    if n:
        yield from postorder(n.left); yield from postorder(n.right); yield n.val

from collections import deque
def level_order(root):     # breadth-first: level by level
    q, out = deque([root] if root else []), []
    while q:
        level = []
        for _ in range(len(q)):
            n = q.popleft(); level.append(n.val)
            if n.left: q.append(n.left)
            if n.right: q.append(n.right)
        out.append(level)
    return out
```

Many tree problems are one recursive function that combines results from children:

```python
def height(n):
    return 0 if n is None else 1 + max(height(n.left), height(n.right))

def diameter(root):                        # longest path between any two nodes (in edges)
    best = 0
    def depth(n):
        nonlocal best
        if not n: return 0
        l, r = depth(n.left), depth(n.right)
        best = max(best, l + r)
        return 1 + max(l, r)
    depth(root)
    return best
```

Deep or degenerate trees overflow recursion limits; production code walking user-supplied trees (JSON, XML, ASTs) should use explicit stacks or limit depth (deeply nested JSON is a known DoS vector against recursive parsers).

## Binary search trees

A **BST** keeps, for every node, smaller keys in the left subtree and larger keys in the right. Search, insert and delete follow one path: O(height).

```python
def bst_insert(root, key):
    if root is None: return TreeNode(key)
    if key < root.val: root.left = bst_insert(root.left, key)
    elif key > root.val: root.right = bst_insert(root.right, key)
    return root

def bst_floor(root, key):                  # largest key ≤ key
    best = None
    while root:
        if root.val == key: return key
        if root.val < key: best, root = root.val, root.right
        else: root = root.left
    return best
```

The problem: inserting sorted keys (1, 2, 3, ...) produces a linked list of height n, and every operation becomes O(n). Real data is often sorted (timestamps, auto-increment IDs), so **balancing** is required.

## Balanced binary search trees

| Tree | Invariant | Height bound | Where used |
|---|---|---|---|
| **AVL** | Subtree heights differ by ≤ 1 at every node | ~1.44 log₂ n | Read-heavy in-memory indexes; lookups slightly faster |
| **Red-black** | Colour rules: no red node has a red child; every root-to-leaf path has the same number of black nodes | ≤ 2 log₂ n | Java `TreeMap`, C++ `std::map`, Linux kernel (scheduler's run queue in CFS, virtual memory areas, epoll), Java `HashMap` tree bins |
| Treap | BST by key + heap by random priority | O(log n) expected | Simple implementations, split/merge operations |
| Splay tree | Recently accessed nodes moved to the root | O(log n) amortized | Caches with locality |
| **Skip list** (not a tree, same role) | Randomized multi-level linked lists | O(log n) expected | Redis sorted sets, LevelDB/RocksDB memtables, Java `ConcurrentSkipListMap` (easy to make lock-free) |

Balancing uses **rotations** — local O(1) restructurings that preserve the in-order sequence:

```text
right rotation at y:

        y                x
       / \              / \
      x   C    →       A   y
     / \                  / \
    A   B                B   C
```

You rarely implement these yourself; you need to know their guarantees, that they offer **ordered operations** (min, max, floor, ceiling, range iteration, rank with augmentation) that hash tables cannot, and their cost: a pointer-heavy node per key, a cache miss per level. A red-black tree with 1 million keys has height ~20–40, so a lookup costs ~20+ cache misses (1–2 µs) — fine for many uses, but slow compared with a hash map or a B-tree.

!!! challenge "Checkpoint: compute B+ tree height"
    Compute the height of a B+ tree indexing 1 billion 8-byte keys with 16 KB pages, assuming 16-byte entries (key plus pointer) and pages 70% full. You are ready to continue if you get a height of 4 levels (or 3 internal levels plus leaves) and can explain why this means about 3–4 page reads per lookup, often fewer with caching.

## B-trees and B+ trees

Disks and SSDs read data in blocks (4–16 KB); even in memory, cache lines are 64 bytes. A **B-tree** stores many keys per node (fan-out of hundreds), so the tree is very shallow.

A **B+ tree** (used by almost every database and many file systems):

- Internal nodes contain only keys and child pointers (high fan-out).
- All values (or row pointers) are in the **leaves**.
- Leaves are linked, so **range scans** walk leaves sequentially.
- Every node is a page (PostgreSQL: 8 KB; InnoDB: 16 KB).

The arithmetic that explains database performance:

```text
page 16 KB, key 8 bytes + child pointer 6 bytes ≈ 14 bytes per entry → fan-out ≈ 1,000+ (≈ 1,200 in practice for InnoDB with 8-byte BIGINT keys)
height 1: 1,000 keys
height 2: 1,000,000
height 3: 1,000,000,000
height 4: 10¹²
```

**A billion-row table index is 3–4 levels deep.** The root and upper levels stay in memory (the buffer pool), so a point lookup typically costs **one or two disk reads** — the reason an indexed lookup in a 1-billion-row table takes about a millisecond and a full scan takes minutes.

Operations:

- **Search**: binary search within each node, descend.
- **Insert**: into the leaf; if the leaf overflows, **split** it into two and push a separator key to the parent (splits can propagate to the root, which is how the tree grows in height — always balanced).
- **Delete**: remove from the leaf; underfull nodes borrow from or merge with siblings (many databases lazily allow underfull pages and rely on maintenance like `VACUUM` / `OPTIMIZE`).

Practical consequences (detailed in Book 21):

- **Sequential keys** (auto-increment, time-ordered UUIDv7) append to the rightmost leaf: few splits, dense pages, hot cache. **Random keys** (UUIDv4) insert all over the tree: random I/O, page splits, ~50–70% full pages, larger indexes. This is why UUIDv7 or ULIDs are preferred for primary keys over UUIDv4.
- Composite indexes are ordered by the first column, then the second: an index on `(customer_id, created_at)` serves `WHERE customer_id = ? ORDER BY created_at` but not `WHERE created_at > ?` alone.
- **Covering indexes** contain all needed columns in the leaf, avoiding a second lookup into the table.

In memory, B-tree-like structures also beat binary trees because of cache lines: Rust's `BTreeMap` uses nodes of up to 11 keys; Google's `btree_map` (Abseil) is often 2–3× faster and much smaller than `std::map`.

## LSM trees (preview)

Write-heavy stores (RocksDB, LevelDB, Cassandra, ScyllaDB, HBase, ClickHouse's MergeTree family in spirit) use **log-structured merge trees**: writes go to an in-memory sorted structure (memtable, often a skip list), which is flushed as an immutable sorted file (SSTable); background **compaction** merges files (a k-way heap merge — Chapter 3). Writes are sequential and fast; reads may check several files, helped by Bloom filters (Chapter 8). Book 21 compares B-trees and LSM trees in depth.

## Tries (prefix trees)

A **trie** stores strings character by character along paths; all keys with a common prefix share the path.

```python
class Trie:
    def __init__(self):
        self.root = {}
    def insert(self, word, weight=1):
        node = self.root
        for ch in word:
            node = node.setdefault(ch, {})
        node["$"] = weight                      # end-of-word marker with a score
    def starts_with(self, prefix, limit=5):
        node = self.root
        for ch in prefix:
            if ch not in node: return []
            node = node[ch]
        results, stack = [], [(node, prefix)]
        while stack:                            # DFS collecting words under the prefix
            n, p = stack.pop()
            for ch, child in n.items():
                if ch == "$": results.append((n["$"], p))
                else: stack.append((child, p + ch))
        return [w for _, w in sorted(results, reverse=True)[:limit]]

t = Trie()
for w, score in [("car", 50), ("cart", 30), ("carbon", 20), ("care", 45), ("dog", 99)]:
    t.insert(w, score)
t.starts_with("car")       # ['car', 'care', 'cart', 'carbon']
```

Lookup costs O(length of key), independent of the number of keys. Production autocomplete stores the top-k completions **at each node** (precomputed) so a keystroke costs O(prefix length), not a subtree walk.

Variants:

| Variant | Idea | Used in |
|---|---|---|
| Radix tree / Patricia trie | Compress chains of single-child nodes into one edge | Linux kernel (page cache was a radix tree, now XArray), HTTP routers (httprouter, Echo, Gin), Redis streams (rax) |
| **Longest-prefix-match tries** | Binary tries on IP address bits | Routers and `ip route` lookups (Linux uses an LC-trie for IPv4 FIB) |
| Ternary search tree | Each node has less/equal/greater children | Memory-efficient dictionaries |
| Adaptive radix tree (ART) | Node sizes 4/16/48/256 chosen by fan-out | Main-memory databases (HyPer, DuckDB indexes) |
| Finite state transducers (FST) | Minimized automata sharing prefixes **and** suffixes | Lucene's term dictionary — billions of terms compactly |
| Merkle Patricia trie | Trie with cryptographic hashes | Ethereum state |

## Segment trees and Fenwick trees

Problem: an array is updated frequently, and you need range aggregates (sum, min, max) over arbitrary ranges. Prefix sums make queries O(1) but updates O(n).

A **Fenwick tree (binary indexed tree)** gives O(log n) for both updates and prefix sums, in a plain array:

```python
class Fenwick:
    def __init__(self, n):
        self.t = [0] * (n + 1)                 # 1-indexed
    def add(self, i, delta):                   # a[i] += delta
        i += 1
        while i < len(self.t):
            self.t[i] += delta
            i += i & -i                        # move to the next responsible node
    def prefix(self, i):                       # sum of a[0..i]
        i += 1; s = 0
        while i > 0:
            s += self.t[i]
            i -= i & -i
        return s
    def range_sum(self, l, r):
        return self.prefix(r) - (self.prefix(l - 1) if l > 0 else 0)
```

A **segment tree** stores aggregates for each segment of the array (root = whole array, children = halves). It supports any associative operation (min, max, gcd, custom merges), range updates with **lazy propagation**, and more complex queries. Uses: leaderboards and rank queries, time-series range aggregates, computational geometry, and competitive programming.

**Interval trees** answer "which intervals overlap this point/interval?" — calendars and booking systems, genomic ranges, and memory region lookups. In databases, the same need is served by range types with GiST indexes (PostgreSQL `tstzrange` with exclusion constraints prevents overlapping bookings).

## Spatial trees

| Structure | Splits | Used for |
|---|---|---|
| k-d tree | Alternating axes | Nearest neighbours in low dimensions (≤ ~10) |
| Quadtree / octree | Space into 4 / 8 cells | Maps, games, collision detection, image compression |
| **R-tree** | Bounding rectangles | PostGIS (GiST), SQLite R*Tree, map applications |
| Geohash / S2 / H3 | Hierarchical cells encoded as strings or integers | "Nearby drivers" (Uber's H3), location indexes in key-value stores |

High-dimensional nearest-neighbour search (vector embeddings, Book 10) defeats these trees ("curse of dimensionality"); approximate graph indexes like **HNSW** and quantized indexes (IVF-PQ) are used instead (Chapter 8).

## What comes next

Trees are a special kind of graph. Chapter 5 covers graphs in general: representations, traversal, topological sort, shortest paths, spanning trees and flows, and where each appears in real systems.

!!! summary "Chapter summary"
    - Trees cut the search space per level; traversals (in/pre/post/level order) and "combine children" recursion solve most tree problems; beware deep recursion.
    - Unbalanced BSTs degrade to O(n) on sorted input; AVL, red-black trees and skip lists guarantee O(log n) with ordered operations.
    - B+ trees use page-sized nodes with fan-out ~1,000, so a billion keys fit in 3–4 levels; sequential keys keep them compact, random UUIDs fragment them.
    - LSM trees trade read cost for fast sequential writes (Book 21).
    - Tries give O(key length) prefix lookups; radix trees, LPM tries, ART and FSTs power routers, kernels, databases and search engines.
    - Fenwick and segment trees give O(log n) updates and range queries; interval and spatial trees handle overlaps and geometry.

!!! exercise "Exercises"
    1. Insert 1 to 100,000 in order into a plain BST and measure height; repeat with shuffled keys and with a library balanced tree.
    2. Compute the height of a B+ tree for 500 million rows with 8 KB pages and 16-byte keys plus 8-byte pointers.
    3. Extend the trie to store the top 5 completions at each node, updated on insert, and measure query time for 1 million words.
    4. Use a Fenwick tree to compute, for each element of an array, how many earlier elements are larger (inversion counting) in O(n log n).
    5. In PostgreSQL, create a bookings table with a `tstzrange` column and an exclusion constraint that prevents overlapping bookings for the same room.

!!! quiz "Quiz"
    1. What happens to a plain BST when keys are inserted in sorted order, and how do balanced trees prevent it?
    2. Why do databases use B+ trees rather than red-black trees for on-disk indexes?
    3. Why do B+ trees keep all values in leaves linked together?
    4. Give a use case where a trie is better than a hash map.
    5. What does a segment tree support that a prefix-sum array does not?
