# Coding Interviews: Patterns and Worked Problems

## Where we are

Chapter 2 covered customer scenarios. This chapter covers the coding round: a method for approaching problems, the core patterns (two pointers, sliding window, hashing, binary search, BFS/DFS, heaps, dynamic programming and others), worked problems and a study plan. The source is Book 00, Chapter 12, with depth in Book 20.

Ideas this chapter uses:

- **Big-O**: how running time or memory grows with input size (Book 00, Chapter 12).
- **Pattern recognition**: matching a problem's shape (sorted input, contiguous range, shortest path) to a known technique.

## How to approach a coding problem

```text
1. Clarify (2–3 min): inputs, outputs, constraints (sizes!), edge cases; restate the problem
2. Examples: work through one normal and one edge case by hand
3. Approach: brute force first (say its complexity), then improve using a pattern
4. Code: clean, named variables, small helpers; talk while coding
5. Test: walk through your examples line by line; check edge cases (empty, one element, duplicates, negatives)
6. Complexity: state time and space
```

Constraints hint at the expected complexity: n ≤ 20 → exponential/backtracking is fine; n ≤ 10³ → O(n²); n ≤ 10⁵–10⁶ → O(n log n) or O(n).

## The core patterns

| Pattern | Signals | Typical problems |
|---|---|---|
| **Hash map / set** | "find pair", "count", "seen before", "group" | Two Sum, anagram groups, first unique character |
| **Two pointers** | Sorted array, pairs, in-place, palindrome | Pair with target in sorted array, remove duplicates, container with most water |
| **Sliding window** | Contiguous subarray/substring with a constraint | Longest substring without repeats, max sum of size k, minimum window substring |
| **Prefix sums** | Range sums, subarray sum equals k | Subarray sum equals k, range queries |
| **Stack / monotonic stack** | Matching brackets, "next greater element" | Valid parentheses, daily temperatures, largest rectangle |
| **Binary search** | Sorted data, or "minimum value that satisfies a condition" | Search insert position, rotated array, Koko eating bananas |
| **Sorting + intervals** | Overlapping ranges, scheduling | Merge intervals, meeting rooms |
| **Heap (priority queue)** | Top k, k-th largest, merge k sorted, scheduling | Top k frequent, k closest points, median of stream |
| **BFS / DFS on graphs and grids** | Connectivity, islands, shortest path (unweighted) | Number of islands, rotting oranges, clone graph |
| **Topological sort** | Dependencies, ordering with prerequisites | Course schedule, build order |
| **Trees (recursion)** | Hierarchies; depth, paths, BST properties | Max depth, validate BST, lowest common ancestor, level order |
| **Backtracking** | All combinations/permutations/subsets | Subsets, permutations, N-Queens, word search |
| **Dynamic programming** | Optimal value or count with overlapping subproblems | Climbing stairs, coin change, longest common subsequence, house robber |
| **Union–find** | Dynamic connectivity, grouping | Number of provinces, redundant connection |
| **Design** | Implement a data structure with given operations | LRU cache, min stack, rate limiter |

!!! challenge "Checkpoint: five patterns in a day"
    Solve one problem for each of five patterns (sliding window, binary search on the answer, BFS on a grid, heap top-k, 1D dynamic programming) within 30 minutes each, explaining aloud. You are ready to continue if you solved at least four, stated time and space complexity for each, and tested an edge case before declaring done.

## Worked problems

### P1. Two Sum (hash map)

Return indices of two numbers that add up to `target`.

```typescript
function twoSum(nums: number[], target: number): [number, number] | null {
  const seen = new Map<number, number>();            // value → index
  for (let i = 0; i < nums.length; i++) {
    const j = seen.get(target - nums[i]);
    if (j !== undefined) return [j, i];
    seen.set(nums[i], i);
  }
  return null;
}
// Time O(n), space O(n). Brute force is O(n²).
```

### P2. Valid parentheses (stack)

```typescript
function isValid(s: string): boolean {
  const pairs: Record<string, string> = { ")": "(", "]": "[", "}": "{" };
  const stack: string[] = [];
  for (const ch of s) {
    if (ch === "(" || ch === "[" || ch === "{") stack.push(ch);
    else if (stack.pop() !== pairs[ch]) return false;
  }
  return stack.length === 0;
}
// Time O(n), space O(n).
```

### P3. Longest substring without repeating characters (sliding window)

```typescript
function lengthOfLongestSubstring(s: string): number {
  const lastIndex = new Map<string, number>();
  let start = 0, best = 0;
  for (let end = 0; end < s.length; end++) {
    const prev = lastIndex.get(s[end]);
    if (prev !== undefined && prev >= start) start = prev + 1;   // shrink window past the repeat
    lastIndex.set(s[end], end);
    best = Math.max(best, end - start + 1);
  }
  return best;
}
// Time O(n), space O(min(n, alphabet)).
```

### P4. Merge intervals (sorting)

```typescript
function merge(intervals: [number, number][]): [number, number][] {
  const sorted = [...intervals].sort((a, b) => a[0] - b[0]);
  const out: [number, number][] = [];
  for (const [s, e] of sorted) {
    const last = out[out.length - 1];
    if (last && s <= last[1]) last[1] = Math.max(last[1], e);
    else out.push([s, e]);
  }
  return out;
}
// Time O(n log n) for sorting, space O(n).
```

### P5. Binary search for the first position where a condition becomes true

A template that solves many problems ("first index ≥ target", "minimum speed that finishes in time"):

```typescript
function firstTrue(lo: number, hi: number, ok: (x: number) => boolean): number {
  // finds the smallest x in [lo, hi] with ok(x) === true, assuming ok is false...false true...true
  while (lo < hi) {
    const mid = lo + Math.floor((hi - lo) / 2);
    if (ok(mid)) hi = mid; else lo = mid + 1;
  }
  return lo;
}

// Koko eating bananas: minimum speed k to eat all piles within h hours
const minEatingSpeed = (piles: number[], h: number) =>
  firstTrue(1, Math.max(...piles), (k) => piles.reduce((t, p) => t + Math.ceil(p / k), 0) <= h);
// Time O(n log maxPile).
```

### P6. Number of islands (grid DFS/BFS)

```typescript
function numIslands(grid: string[][]): number {
  const rows = grid.length, cols = grid[0]?.length ?? 0;
  let count = 0;
  const sink = (r: number, c: number) => {
    const stack = [[r, c]];                          // iterative DFS avoids recursion limits
    grid[r][c] = "0";
    while (stack.length) {
      const [y, x] = stack.pop()!;
      for (const [dy, dx] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
        const ny = y + dy, nx = x + dx;
        if (ny >= 0 && ny < rows && nx >= 0 && nx < cols && grid[ny][nx] === "1") {
          grid[ny][nx] = "0";
          stack.push([ny, nx]);
        }
      }
    }
  };
  for (let r = 0; r < rows; r++)
    for (let c = 0; c < cols; c++)
      if (grid[r][c] === "1") { count++; sink(r, c); }
  return count;
}
// Time O(rows × cols), space O(rows × cols) worst case. Mention it mutates the input (copy if not allowed).
```

### P7. Top k frequent elements (bucket sort or heap)

```typescript
function topKFrequent(nums: number[], k: number): number[] {
  const freq = new Map<number, number>();
  for (const n of nums) freq.set(n, (freq.get(n) ?? 0) + 1);
  const buckets: number[][] = Array.from({ length: nums.length + 1 }, () => []);
  for (const [n, f] of freq) buckets[f].push(n);
  const out: number[] = [];
  for (let f = buckets.length - 1; f > 0 && out.length < k; f--) out.push(...buckets[f]);
  return out.slice(0, k);
}
// Time O(n), space O(n). A min-heap of size k gives O(n log k).
```

### P8. Course schedule (topological sort, Kahn's algorithm)

```typescript
function canFinish(numCourses: number, prerequisites: [number, number][]): boolean {
  const graph: number[][] = Array.from({ length: numCourses }, () => []);
  const indegree = new Array(numCourses).fill(0);
  for (const [course, pre] of prerequisites) { graph[pre].push(course); indegree[course]++; }
  const queue = indegree.flatMap((d, i) => (d === 0 ? [i] : []));
  let taken = 0;
  while (queue.length) {
    const c = queue.shift()!;                         // fine for interviews; use an index pointer for large inputs
    taken++;
    for (const next of graph[c]) if (--indegree[next] === 0) queue.push(next);
  }
  return taken === numCourses;                        // false means a cycle exists
}
// Time O(V + E), space O(V + E).
```

### P9. Coin change (dynamic programming)

Minimum number of coins to make `amount`, or −1.

```typescript
function coinChange(coins: number[], amount: number): number {
  const dp = new Array(amount + 1).fill(Infinity);
  dp[0] = 0;                                          // dp[a] = min coins for amount a
  for (let a = 1; a <= amount; a++)
    for (const c of coins)
      if (c <= a && dp[a - c] + 1 < dp[a]) dp[a] = dp[a - c] + 1;
  return dp[amount] === Infinity ? -1 : dp[amount];
}
// Time O(amount × coins), space O(amount).
```

How to approach DP: define the state in words ("dp[a] is..."), write the recurrence, set base cases, choose iteration order, then optimize space if possible.

### P10. LRU cache (design)

```typescript
class LRUCache<K, V> {
  private map = new Map<K, V>();                     // Map preserves insertion order
  constructor(private capacity: number) {}
  get(key: K): V | undefined {
    if (!this.map.has(key)) return undefined;
    const value = this.map.get(key)!;
    this.map.delete(key); this.map.set(key, value);   // move to most-recent position
    return value;
  }
  put(key: K, value: V) {
    this.map.delete(key);
    this.map.set(key, value);
    if (this.map.size > this.capacity) this.map.delete(this.map.keys().next().value!);  // evict least recent
  }
}
// O(1) per operation. In languages without ordered maps: hash map + doubly linked list.
```

### P11. Validate a binary search tree (tree recursion with bounds)

```typescript
type TreeNode = { val: number; left: TreeNode | null; right: TreeNode | null };
function isValidBST(node: TreeNode | null, low = -Infinity, high = Infinity): boolean {
  if (!node) return true;
  if (node.val <= low || node.val >= high) return false;
  return isValidBST(node.left, low, node.val) && isValidBST(node.right, node.val, high);
}
// Time O(n), space O(height). Common mistake: only comparing with direct children.
```

### P12. Subsets (backtracking)

```typescript
function subsets(nums: number[]): number[][] {
  const out: number[][] = [];
  const current: number[] = [];
  const backtrack = (start: number) => {
    out.push([...current]);
    for (let i = start; i < nums.length; i++) {
      current.push(nums[i]);
      backtrack(i + 1);
      current.pop();                                  // undo the choice
    }
  };
  backtrack(0);
  return out;
}
// Time O(n × 2ⁿ), space O(n) recursion (plus output).
```

## A study plan

- Learn patterns, not individual problems: solve 5–10 problems per pattern, from easy to medium.
- Aim for roughly 150 well-understood problems rather than 500 rushed ones; revisit ones you failed after a few days (spaced repetition).
- Time yourself (25–35 minutes for a medium), and practise explaining out loud.
- Do mock interviews with peers; get comfortable being watched while thinking.
- For frontend roles, balance with practical JavaScript problems (Book 15A, Chapter 5); for backend and FDE roles, include practical data-processing tasks (parse logs, transform JSON, call paginated APIs).


## What comes next

Chapter 4 covers the round that decides many offers: behavioural interviews, plus questions to ask and handling offers.

!!! quiz "Quiz"
    1. Find the length of the longest substring without repeating characters. Which pattern, and what complexity?
    2. How do you recognise that "binary search on the answer" applies?
    3. Find the k most frequent elements in an array of n items. Give an O(n log k) approach and an O(n) approach.
    4. Why use BFS rather than DFS for the shortest path in an unweighted grid?
    5. Climbing stairs with 1 or 2 steps: write the recurrence and reduce memory to O(1).
