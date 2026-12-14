# Data Structures and Algorithms: The Practical Core

## Where we are

Chapter 2 showed that some operations (memory, disk, network) are much slower than others. This chapter looks at a different source of slowness: how the amount of work grows as the data grows. A loop that is instant for 100 items can take minutes for 100,000. Book 20 goes much deeper; this chapter gives the practical core you need for web work.

Ideas this chapter uses:

- **Array**: values stored next to each other in memory, accessed by position (Chapter 2's memory, Chapter 3's bytes).
- **Function and recursion**: a function is a named piece of code; recursion is a function calling itself on a smaller input.
- **Operations per second**: a modern CPU core runs roughly 10⁸–10⁹ simple operations per second, which lets you turn a step count into a time estimate.

## Why this matters for web engineers

You will not implement a red-black tree at work. But you will constantly choose: should I use an array or a map? Why is this page slow with 10,000 items? Why does the database need an index? These are data structure and algorithm questions. And most interviews test them.

## First principle: Big-O measures how work grows

**Big-O notation** describes how the time (or memory) of an algorithm grows as the input size `n` grows. It ignores constant details and focuses on the shape of growth.

| Big-O | Name | Example | n = 1,000 → steps |
|---|---|---|---|
| O(1) | Constant | Read `arr[5]`, look up a key in a hash map | 1 |
| O(log n) | Logarithmic | Binary search in a sorted list; database B-tree index | ~10 |
| O(n) | Linear | Loop through a list once | 1,000 |
| O(n log n) | Linearithmic | Good sorting (merge sort, Timsort) | ~10,000 |
| O(n²) | Quadratic | Loop inside a loop over the same list | 1,000,000 |
| O(2ⁿ) | Exponential | Try every subset | more than atoms in the universe |

!!! simple "In simple words"
    O(1): instant no matter how big. O(log n): grows very slowly (doubling the data adds one step). O(n): double the data, double the time. O(n²): double the data, **four times** the time. Avoid O(n²) on large data.

!!! example "A real O(n²) bug"
    ```javascript
    // For each order, find its user: O(orders × users)
    const result = orders.map(o => ({
      ...o,
      user: users.find(u => u.id === o.userId)   // find() is O(n) inside map(): O(n²)
    }));
    ```
    With 10,000 orders and 10,000 users = 100 million comparisons. Fix with a hash map:
    ```javascript
    const usersById = new Map(users.map(u => [u.id, u]));   // O(n) once
    const result = orders.map(o => ({ ...o, user: usersById.get(o.userId) }));  // O(1) each
    ```
    Now it is ~20,000 operations. Same result, 5,000× less work.

## The essential data structures

### Array (list)

Items stored in order, side by side in memory.

- Get by index `arr[i]`: **O(1)**.
- Add/remove at the end: **O(1)** (amortized).
- Add/remove at the start or middle: **O(n)** (everything shifts).
- Search for a value: **O(n)** (unless sorted → binary search O(log n)).

### Hash map (dictionary, object, `Map`, `dict`)

Stores key → value pairs. A **hash function** turns the key into a slot number, so lookup jumps straight there.

- Insert, lookup, delete by key: **O(1)** on average.
- No order guarantee (in general), uses more memory.
- The most useful structure in everyday programming. Caches (Redis), database indexes on equality, deduplication, counting — all hash maps at heart.

### Set

Like a hash map with only keys. "Have I seen this before?" in O(1).

```javascript
const seen = new Set();
for (const email of emails) {
  if (seen.has(email)) console.log("duplicate:", email);
  seen.add(email);
}
```

### Stack (last in, first out — LIFO)

Push on top, pop from top: the last item added is the first removed (LIFO). Used for: undo history, function call stack, matching brackets, depth-first search.

### Queue (first in, first out — FIFO)

Add at the back, remove from the front: the first item added is the first removed (FIFO). Used for: task processing, breadth-first search, message queues in backend systems (Book 06).

### Linked list

Each item points to the next. Insert/delete in the middle is O(1) if you already have the node, but finding an item is O(n). Rare in day-to-day web code; common in interviews; used inside other structures (LRU caches).

### Tree

Nodes with children. No cycles. Examples you already know: the **DOM** (HTML elements), the file system, JSON, React component trees, comment threads.

- **Binary Search Tree (BST)**: left child < node < right child → search in O(log n) if balanced.
- **B-tree / B+ tree**: a "wide" balanced tree with many children per node. **This is how database indexes work** (Book 05/07). It keeps lookups O(log n) with very few disk reads.
- **Trie (prefix tree)**: each edge is a character. Perfect for **autocomplete** (Book 03 case study).
- **Heap**: a tree where the parent is always smaller (min-heap) or larger (max-heap) than its children. Get the min/max in O(1), insert/remove in O(log n). Used for priority queues, "top K" problems, schedulers.

### Graph

Nodes connected by edges, cycles allowed. Social networks (friends), maps (roads), dependencies (npm packages), web links, recommendation systems, workflows of AI agents (Book 11).

- **BFS** (breadth-first search): explore neighbors level by level using a queue. Finds shortest path in unweighted graphs ("degrees of separation").
- **DFS** (depth-first search): go deep first using a stack/recursion. Cycle detection, topological sort (build order of dependencies).
- **Dijkstra**: shortest path with weights (maps, routing).

## Essential algorithms and techniques

### Sorting

Use your language's built-in sort (O(n log n)). Know that it exists, that it is O(n log n), and how to pass a comparator:

```javascript
products.sort((a, b) => a.price - b.price);  // ascending by price
```

!!! warning "JavaScript sort trap"
    `[10, 9, 1].sort()` returns `[1, 10, 9]` because the default sort compares as **strings**. Always pass a comparator for numbers.

### Binary search

On **sorted** data, check the middle; discard the half that cannot contain the target; repeat. O(log n). One million items → ~20 steps.

```javascript
function binarySearch(arr, target) {
  let lo = 0, hi = arr.length - 1;
  while (lo <= hi) {
    const mid = Math.floor((lo + hi) / 2);
    if (arr[mid] === target) return mid;
    if (arr[mid] < target) lo = mid + 1;
    else hi = mid - 1;
  }
  return -1;
}
```

### Two pointers and sliding window

Walk through an array with two indexes instead of nested loops, turning O(n²) into O(n). Used for "longest substring without repeats", "pair that sums to X in a sorted array", and also in real systems: **rate limiters** use sliding windows over time (Book 06).

### Recursion

A function that calls itself on a smaller piece of the problem, with a **base case** that stops it. Natural for trees (render a comment thread with replies to replies).

```javascript
function countComments(comment) {
  return 1 + comment.replies.reduce((sum, r) => sum + countComments(r), 0);
}
```

### Memoization and dynamic programming

**Memoization**: remember results of expensive function calls so you do not recompute them. This is the same idea as caching in systems — just inside one program.

```javascript
const memo = new Map();
function fib(n) {
  if (n <= 1) return n;
  if (memo.has(n)) return memo.get(n);
  const v = fib(n - 1) + fib(n - 2);
  memo.set(n, v);
  return v;
}
```

Without memo, `fib(50)` takes billions of calls. With memo, 50.

!!! challenge "Checkpoint: measure growth"
    Write a program that finds duplicate values in a list two ways: with two nested loops, and with a hash set. Time both for 1,000, 10,000 and 100,000 random numbers. You are ready to continue if your measurements show roughly 100× growth for the nested loops when n grows 10×, and roughly 10× for the set, and you can explain why.

## How DSA shows up in real web systems

| Concept | Where you meet it |
|---|---|
| Hash map | Caches, session stores, dedup, joining data in code, Redis |
| B-tree | Database indexes (PostgreSQL, MySQL) |
| Trie | Autocomplete, routing tables in web frameworks |
| Queue | Job queues, message brokers (SQS, Kafka, RabbitMQ) |
| Heap | Top-K trending items, scheduling, Dijkstra |
| Graph | Social features, dependency resolution, agent workflows |
| Tree diffing | React's reconciliation (comparing old and new UI trees) |
| Consistent hashing | Spreading data across cache/database servers |
| Bloom filter | "Definitely not seen" checks with tiny memory (databases, CDNs) |
| Sliding window | Rate limiting, metrics over the last 5 minutes |
| Binary search | git bisect, debugging, finding versions |

## How to practice

- Learn patterns, not individual problems: hash map lookup, two pointers, sliding window, BFS/DFS, binary search, heap/top-K, recursion/backtracking, dynamic programming.
- Practice on LeetCode/NeetCode-style lists: ~150 well-chosen problems cover most interviews.
- Always state the Big-O of your solution, time and space.

## What comes next

This completes the technical foundations: the machine, data, networks, DNS, HTTP, tools and algorithms. The last chapter of this book turns them into a plan: the order in which to read the rest of the library and what to build at each stage.

!!! summary "Chapter summary"
    - Big-O describes growth. Avoid O(n²) on large inputs; hash maps often fix it.
    - Know arrays, hash maps, sets, stacks, queues, trees (BST, B-tree, trie, heap), graphs.
    - Know sorting, binary search, two pointers, sliding window, recursion, memoization, BFS/DFS.
    - These ideas power real systems: indexes, caches, queues, rate limiters, React.

!!! exercise "Exercises"
    1. Given a list of 100,000 emails, find duplicates in O(n).
    2. Write a function that checks if brackets `({[]})` are balanced using a stack.
    3. Given a comment tree, write a recursive function that finds the deepest reply level.
    4. Explain why a database index makes `WHERE email = 'x'` fast (hint: B-tree, O(log n)).

!!! quiz "Quiz"
    1. Finding duplicate emails among 100,000 users with two nested loops takes about how many comparisons? At 10⁸ comparisons per second, how long is that? What does a hash set reduce it to?
    2. At most how many comparisons does binary search need to find an item among 1 billion sorted items?
    3. Choose a data structure for each: undo history, a print job line, autocomplete on 1 million product names, keeping the top 10 scores from a stream, shortest path in an unweighted graph.
    4. Naive recursive `fib(40)` makes about 331 million calls. How many distinct values are computed if you add memoization, and why is the difference so large?
    5. Why do databases use B-trees for indexes instead of binary search trees?
