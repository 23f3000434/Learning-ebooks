# Arrays, Strings and Hash Tables

## Where we are

Chapter 1 set up the cost model. This chapter covers the structures with the best constant factors: arrays (contiguous, cache-friendly, O(1) indexing), strings (arrays of encoded characters, from Book 16, Chapter 1), hash tables (how hashing, collisions, load factor and resizing really work), and sets, bitsets and bitmaps.

Ideas this chapter uses:

- **Hash function**: maps a key to a number spread evenly across a range (Book 00, Chapter 3).
- **Contiguous memory and cache lines**: neighbouring elements arrive together (Book 16, Chapter 4).
- **Amortised cost**: average cost per operation over a sequence (Chapter 1).

## The problem

Most production code manipulates arrays, strings and hash maps. Most performance problems in that code come from not knowing how these structures are laid out and what each operation costs: resizing, rehashing, hash collisions (including attacker-chosen ones), Unicode surprises, and memory overhead. This chapter covers how they work inside and the problem-solving techniques built on them.

## First principle: contiguous memory gives O(1) indexing and fast scanning; hashing turns a key into an array index

## Arrays

An array stores elements of equal size **contiguously**. The address of element i is `base + i × element_size` — one multiplication and addition, so indexing is O(1), and sequential scans use every byte of every cache line fetched.

| Operation | Static array | Dynamic array |
|---|---|---|
| Index read/write | O(1) | O(1) |
| Append at end | — | O(1) amortized (Chapter 1) |
| Insert/delete at position i | O(n − i) (shift elements) | O(n − i) |
| Search unsorted | O(n) | O(n) |
| Search sorted (binary search) | O(log n) | O(log n) |

### Multi-dimensional arrays and layout

A 2D array is stored row by row (**row-major**: C, C++, Java arrays of arrays, NumPy default) or column by column (**column-major**: Fortran, MATLAB, R, Julia). Iterating in storage order is much faster:

```c
// matrix of 4096 x 4096 doubles = 128 MB
for (int i = 0; i < N; i++) for (int j = 0; j < N; j++) sum += m[i][j];   // row order: ~0.04 s
for (int j = 0; j < N; j++) for (int i = 0; i < N; i++) sum += m[i][j];   // column order: ~0.6 s
```

The same idea at larger scale: **columnar databases** (ClickHouse, Parquet, DuckDB — Books 21 and 28) store each column contiguously so analytic queries scan only needed columns.

### Array techniques

**Two pointers** — walk from both ends or at two speeds:

```python
def two_sum_sorted(a, target):          # O(n) on a sorted array
    i, j = 0, len(a) - 1
    while i < j:
        s = a[i] + a[j]
        if s == target: return i, j
        if s < target: i += 1
        else: j -= 1
    return None
```

**Sliding window** — maintain a window over a sequence and update it incrementally instead of recomputing:

```python
def longest_unique_substring(s):        # O(n): each index enters and leaves the window once
    last = {}
    start = best = 0
    for i, ch in enumerate(s):
        if ch in last and last[ch] >= start:
            start = last[ch] + 1
        last[ch] = i
        best = max(best, i - start + 1)
    return best
# longest_unique_substring("abcabcbb") == 3
```

Real uses: rate limiters over the last 60 seconds, moving averages in monitoring, the maximum in a time window (with a monotonic deque — Chapter 3).

**Prefix sums** — precompute cumulative sums so any range sum is O(1):

```python
prefix = [0]
for x in sales: prefix.append(prefix[-1] + x)
def range_sum(l, r):                    # sum of sales[l..r] inclusive
    return prefix[r + 1] - prefix[l]
```

The 2D version (summed-area tables) powers fast box filters in image processing; **difference arrays** do the reverse (O(1) range updates, then one prefix pass).

**Binary search on the answer** — when a yes/no condition is monotonic, search the answer space:

```python
def min_capacity_to_ship(weights, days):       # smallest capacity that ships everything in `days`
    def can(cap):
        used, load = 1, 0
        for w in weights:
            if load + w > cap:
                used, load = used + 1, 0
            load += w
        return used <= days
    lo, hi = max(weights), sum(weights)
    while lo < hi:
        mid = (lo + hi) // 2
        if can(mid): hi = mid
        else: lo = mid + 1
    return lo
```

Binary search is notoriously easy to get wrong: use one consistent convention (half-open `[lo, hi)` or "find first true"), and remember the overflow bug `mid = (lo + hi) / 2` in fixed-width integers — Java's `Arrays.binarySearch` had it until 2006; write `lo + (hi - lo) / 2`.

## Strings

A string is an array of **code units**, and the encoding decides what a "character" is:

| Encoding | Unit | Used by |
|---|---|---|
| UTF-8 | 1 byte; a character takes 1–4 bytes | Files, network, Linux, Go, Rust, most of the web |
| UTF-16 | 2 bytes; characters outside the BMP take 2 units (surrogate pairs) | Java, JavaScript, C#, Windows APIs |
| Python 3 `str` | 1, 2 or 4 bytes per code point (chosen per string) | CPython (PEP 393) |

What users see as one character (a **grapheme cluster**) may be several code points:

```javascript
"\u00e9".length        // 1   (é as one code point, U+00E9)
"e\u0301".length       // 2   (e + combining acute accent U+0301) — renders identically
"👍🏽".length          // 4   (2 code points, each a surrogate pair in UTF-16)
"👨‍👩‍👧".length          // 8   (3 emoji joined by zero-width joiners)
[..."👨‍👩‍👧"].length     // 5   code points
new Intl.Segmenter().segment("👨‍👩‍👧")   // 1 grapheme
```

Consequences in real systems:

- Truncating by bytes or code units can cut a character in half (invalid UTF-8, broken emoji). Truncate by grapheme for display text.
- Length limits ("max 280 characters") must define what is counted.
- **Normalize** before comparing or using strings as keys (`"é"` vs `"é"`): NFC for storage and comparison, NFKC for identifiers (it also maps lookalike compatibility characters). Usernames that differ only by normalization or by confusable characters (Cyrillic `а` vs Latin `a`) are a security issue.
- Case-insensitive comparison is locale-dependent (Turkish dotted/dotless i); use case folding (`str.casefold()` in Python) and locale-aware collation (ICU) for sorting human text.
- Strings are immutable in Java, Python, JavaScript, Go and C#: every modification creates a new string. Build with `StringBuilder`, `"".join(parts)`, `strings.Builder`.

### String algorithms

| Problem | Naive | Better |
|---|---|---|
| Find pattern of length m in text of length n | O(n·m) | **KMP** O(n + m) via a failure function; **Boyer–Moore** (skips ahead; basis of `grep` and many `memmem` implementations, often sublinear in practice); **Rabin–Karp** rolling hash (good for many patterns or plagiarism detection) |
| Many patterns at once | O(n · total) | **Aho–Corasick** automaton: O(n + total + matches) — used in intrusion detection, antivirus, content filtering |
| Longest common substring, repeated substrings | O(n²) or worse | Suffix arrays / suffix automata: O(n log n) or O(n) |
| Edit distance (typos, diffs) | — | Dynamic programming O(n·m) (Chapter 7); Myers' diff algorithm O((n+m)·D) used by `git diff` |
| Fuzzy search at scale | — | Trigram indexes (PostgreSQL `pg_trgm`), BK-trees, Levenshtein automata (Lucene) |

Rolling hash (Rabin–Karp) — the hash of the next window is computed from the previous one in O(1):

```python
def rabin_karp(text, pat, base=256, mod=1_000_000_007):
    n, m = len(text), len(pat)
    if m > n: return -1
    high = pow(base, m - 1, mod)
    hp = ht = 0
    for i in range(m):
        hp = (hp * base + ord(pat[i])) % mod
        ht = (ht * base + ord(text[i])) % mod
    for i in range(n - m + 1):
        if hp == ht and text[i:i + m] == pat:       # verify to rule out collisions
            return i
        if i + m < n:
            ht = ((ht - ord(text[i]) * high) * base + ord(text[i + m])) % mod
    return -1
```

The same rolling-hash idea drives **content-defined chunking** in backup tools and deduplication systems (restic, borg, rsync's rolling checksum): chunk boundaries are placed where the rolling hash matches a pattern, so inserting bytes early in a file changes only nearby chunks.

!!! challenge "Checkpoint: build a hash map"
    Implement a hash map with open addressing and linear probing in any language: `put`, `get`, `delete` (with tombstones) and resizing at 0.7 load factor. Test it against the built-in map with 1 million random operations. You are ready to continue if all results match and you can explain why deletion needs tombstones.

## Hash tables

A hash table stores key–value pairs in an array of **buckets**. A **hash function** maps a key to an integer; `hash mod capacity` (or `hash & (capacity − 1)` when capacity is a power of two) chooses the bucket. With a good hash function and a bounded **load factor** (entries ÷ buckets), operations are **O(1) expected**.

### Collision handling

| Strategy | How | Used by |
|---|---|---|
| **Separate chaining** | Each bucket holds a linked list (or tree) of entries | Java `HashMap` (lists that convert to red-black trees when a bucket exceeds 8 entries), Go maps (buckets of 8 entries + overflow buckets), C++ `std::unordered_map` |
| **Open addressing** | Entries stored in the array itself; on collision, probe other slots (linear, quadratic, double hashing) | Python `dict`, Rust `HashMap`, Abseil/Swiss tables, Go maps since 1.24 (Swiss tables) |
| Robin Hood hashing | Open addressing that moves entries to equalize probe distances | Some Rust and C++ libraries |
| Cuckoo hashing | Two hash functions; an insert may evict and relocate entries; lookups check exactly 2 slots | Network switches, some databases |

**Swiss tables** store a 1-byte "control" tag (7 bits of the hash) per slot in a separate array; a lookup compares 16 tags at once with one SIMD instruction and only then touches the full entries — far fewer cache misses than chaining.

### Load factor and resizing

When the load factor exceeds a threshold (Java `HashMap`: 0.75; Python `dict`: ~2/3; Swiss tables: 7/8), the table grows (usually doubles) and **rehashes** every entry — an O(n) pause, O(1) amortized. Pre-size maps when you know the count (`new HashMap<>(expected * 4 / 3 + 1)`, `make(map[K]V, n)`) to avoid repeated rehashing.

### Hash function quality and hash flooding

If many keys land in the same bucket, operations degrade to O(n). Attackers can cause this deliberately: in 2011, researchers showed that sending HTTP POST requests with tens of thousands of crafted parameter names that all collide made PHP, Java, Python, Ruby and ASP.NET servers spend minutes of CPU per request (**hash flooding DoS**). Defences now standard:

- **Randomized, keyed hash functions**: SipHash (Python, Rust's default, Ruby), per-process random seeds (Python's `PYTHONHASHSEED`, Go's per-map seed). This is why Python `dict` iteration order of string sets differs between runs, and why you must never rely on hash values being stable across processes.
- Tree bins in Java `HashMap` bound worst-case bucket cost to O(log n).
- Limits on the number of request parameters and JSON keys in web frameworks.

Fast non-cryptographic hashes (xxHash, wyhash, MurmurHash3, FxHash) are fine when keys are not attacker-controlled; cryptographic hashes (SHA-256, BLAKE3) are for integrity and content addressing, not hash tables.

### Rules for keys

- A key's hash and equality must be **consistent**: if `a.equals(b)` then `a.hashCode() == b.hashCode()` (Java), `__eq__`/`__hash__` (Python), `Hash` + `Eq` (Rust).
- **Never mutate a key** after inserting it: its hash changes and the entry becomes unreachable (a "lost" entry and a memory leak).
- Floating-point keys are dangerous (`NaN != NaN`, `0.0 == -0.0`).
- Composite keys: tuples/records with derived hashing, not string concatenation (`"ab" + "c" == "a" + "bc"`).

### Ordered vs unordered maps

| Need | Structure | Complexity |
|---|---|---|
| Exact lookup only | Hash map | O(1) expected |
| Sorted iteration, range queries, floor/ceiling | Balanced tree map (Java `TreeMap`, C++ `std::map`, Rust `BTreeMap`) | O(log n) |
| Insertion order | Python `dict` (guaranteed since 3.7), Java `LinkedHashMap`, JavaScript `Map` | O(1) expected |
| LRU eviction | Hash map + doubly linked list (Chapter 3) | O(1) |

### Hashing patterns in problem solving

```python
from collections import Counter, defaultdict

Counter("mississippi").most_common(2)       # [('i', 4), ('s', 4)]  frequency counting

groups = defaultdict(list)                   # grouping: anagrams share a sorted signature
for w in ["eat", "tea", "tan", "ate", "nat", "bat"]:
    groups["".join(sorted(w))].append(w)
# {'aet': ['eat', 'tea', 'ate'], 'ant': ['tan', 'nat'], 'abt': ['bat']}

def subarrays_with_sum(nums, k):             # prefix sum + hash map: count subarrays summing to k, O(n)
    count, total, seen = 0, 0, {0: 1}
    for x in nums:
        total += x
        count += seen.get(total - k, 0)
        seen[total] = seen.get(total, 0) + 1
    return count
```

## Sets, bitsets and bitmaps

- **Hash sets** are hash maps without values.
- **Bitsets** represent sets of small integers as bits: membership, union (OR), intersection (AND) on 64 elements per machine word. 10 million user IDs as a bitset take 1.25 MB.
- **Roaring bitmaps** compress sparse and dense regions differently and support fast set operations; used in Lucene/Elasticsearch, Druid, Pinot, ClickHouse, Spark and Apache Kylin for filtering and analytics on billions of rows.

## What comes next

Arrays and hash tables give fast access by position and key. Many problems need order instead: last-in-first-out, first-in-first-out, or always the smallest item. Chapter 3 covers linked lists, stacks, queues and heaps.

!!! summary "Chapter summary"
    - Arrays give O(1) indexing and cache-friendly scans; layout order (row vs column major) changes speed by 10×+.
    - Core array techniques: two pointers, sliding window, prefix sums and difference arrays, binary search on the answer (with careful conventions).
    - Strings are arrays of code units; graphemes, normalization, case folding and encodings cause real bugs; build strings with builders.
    - String search: KMP, Boyer–Moore, Rabin–Karp (and rolling hashes for chunking), Aho–Corasick for many patterns.
    - Hash tables: chaining vs open addressing (Swiss tables), load factors and rehashing, randomized hashing against flooding, and strict key rules.
    - Choose hash maps, tree maps or ordered maps by the operations you need; use bitsets and Roaring bitmaps for dense integer sets.

!!! exercise "Exercises"
    1. Benchmark row-order vs column-order traversal of a 4096×4096 matrix in C or NumPy (`np.sum(a, axis=...)` with C and Fortran order).
    2. Implement a sliding-window rate limiter that allows at most N events in the last 60 seconds per user, using a deque per user.
    3. Write a function that truncates a string to at most N grapheme clusters in JavaScript using `Intl.Segmenter`, and test it with emoji and combining accents.
    4. Implement an open-addressing hash table with linear probing and tombstones for deletion; measure probe lengths at load factors 0.5, 0.75 and 0.9.
    5. Generate 50,000 keys that collide in a toy hash function and measure insertion time; repeat with a seeded SipHash-style hash.

!!! quiz "Quiz"
    1. Why do hash tables degrade to O(n) per operation, and what attack exploits this?
    2. Why does Python's `s += c` in a loop risk O(n²), and what is the fix?
    3. Why can open addressing be faster than chaining in practice?
    4. How many bytes does a bitset need for the numbers 0 to 1 billion, and what is it useful for?
    5. Two strings with the same characters in different orders must be detected among 1 million strings. Describe an O(total length) approach.
