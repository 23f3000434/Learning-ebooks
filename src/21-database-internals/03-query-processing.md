# Query Processing: Parsing, Planning, Joins and Reading EXPLAIN

## Where we are

Chapter 2 covered access paths. This chapter covers how a query runs: parsing, rewriting, planning with cost estimates from statistics, the iterator (Volcano) execution model, access paths, join algorithms (nested loop, hash join, merge join), aggregation and sorting, and reading `EXPLAIN ANALYZE` to find and fix bad plans.

Ideas this chapter uses:

- **Cost-based optimisation**: choosing the plan with the lowest estimated cost from statistics about the data.
- **Hash table and sorting**: the structures behind hash joins and merge joins (Book 20, Chapters 2 and 6).
- **Cardinality**: the number of rows an operation produces.

## The problem

The same SQL query runs in 3 ms on Monday and 40 seconds on Tuesday with no code change: the planner chose a different plan after statistics changed. A report query joins six tables and nobody can tell why it is slow. You cannot tune what you cannot read; `EXPLAIN` is the most important performance tool in relational databases, and reading it requires knowing how queries are executed.

## First principle: SQL says what you want; the optimizer enumerates ways to compute it, estimates each one's cost from statistics, and runs the cheapest — so bad estimates produce bad plans

## The pipeline

```text
SQL text
  → parser: syntax tree
  → analyzer: resolve tables, columns, types, permissions
  → rewriter: expand views, apply rules (and row-level security policies)
  → planner/optimizer: choose access paths, join order, join algorithms, aggregation strategy → plan tree
  → executor: run the plan, pulling rows through operators
```

**Prepared statements** parse and analyze once; PostgreSQL may switch to a **generic plan** after 5 executions if it is not more expensive than custom plans — occasionally a source of sudden slowness when a generic plan is poor for skewed parameter values (`plan_cache_mode = force_custom_plan` is the escape hatch).

## The executor: the iterator (Volcano) model

Each plan node is an operator with `open()`, `next()`, `close()`. The root calls `next()` on its child, which calls its children, and so on — rows are **pulled** one at a time through the tree. Operators that must see all input before producing output (sort, hash build, aggregation) are **blocking**; others (scan, filter, nested loop) stream.

Analytical engines (DuckDB, ClickHouse, Snowflake, Velox, DataFusion) instead process **vectors/batches** of thousands of values per call (vectorized execution, Chapter 8) or compile queries to machine code (HyPer, Umbra; PostgreSQL has optional LLVM JIT for expressions).

## Access paths

Chapter 2 covered scans: sequential, index, index-only, bitmap. The planner estimates each from:

- Table size in pages and rows (`pg_class.relpages`, `reltuples`).
- Column statistics in `pg_stats`: fraction of NULLs, number of distinct values, **most common values (MCV)** with frequencies, **histogram** bounds, and **correlation** between physical order and column order.
- Cost constants: `seq_page_cost` (1.0), `random_page_cost` (4.0 by default; set to ~1.1 on SSDs), `cpu_tuple_cost`, `cpu_operator_cost`, `effective_cache_size`.

```sql
SELECT attname, n_distinct, most_common_vals, most_common_freqs, correlation
FROM pg_stats WHERE tablename = 'orders' AND attname = 'status';
--  attname | n_distinct | most_common_vals              | most_common_freqs        | correlation
--  status  |          4 | {shipped,delivered,pending,cancelled} | {0.62,0.30,0.05,0.03} | 0.21
```

With these, `WHERE status = 'pending'` is estimated at 5% of rows; `WHERE status = 'shipped'` at 62% (sequential scan likely).

!!! challenge "Checkpoint: fix a misestimate"
    Create two tables with correlated columns (for example `city` and `zip_code`), query with filters on both, and compare estimated and actual rows in `EXPLAIN ANALYZE`. Then create extended statistics (`CREATE STATISTICS ... (dependencies)`) and `ANALYZE`. You are ready to continue if the estimate gets closer to the actual count and you can explain why the planner multiplied selectivities before.

## Join algorithms

| Algorithm | How | Cost | Best when |
|---|---|---|---|
| **Nested loop** | For each outer row, look up matching inner rows (ideally via an index) | O(outer × inner lookup) | Small outer side and an index on the inner join key; LIMIT queries |
| **Hash join** | Build a hash table on the smaller input's key; probe with each row of the other | O(n + m), memory for the build side | Large unsorted inputs, equality joins |
| **Merge join** | Both inputs sorted on the key; walk them together | O(n + m) after sorting | Inputs already sorted (indexes), very large inputs, range-friendly |

When the hash table exceeds `work_mem`, PostgreSQL splits it into **batches** written to disk (`Batches: 8` in EXPLAIN ANALYZE) — still correct, slower. Similarly sorts spill as "external merge" (Book 20, Chapter 6).

`work_mem` is per operation per query (a complex query with 5 hashes/sorts can use 5 × `work_mem`, times parallel workers, times concurrent connections) — set it moderately globally and raise it per session for heavy reports: `SET work_mem = '256MB'`.

## Join order

For n tables there are many join orders (n! orders of left-deep trees; more with bushy trees). Choosing badly can cost orders of magnitude: joining two large tables first and filtering afterwards versus filtering a small table first and joining outward.

PostgreSQL uses **dynamic programming** over subsets of relations (System R style) up to `geqo_threshold` (12) tables, and a genetic algorithm above that. `join_collapse_limit` (8) limits how much it reorders explicit JOINs. MySQL uses a greedy search with heuristics; commercial optimizers use transformation-based (Cascades) frameworks (SQL Server, CockroachDB, Apache Calcite).

## Cardinality estimation: where plans go wrong

The planner multiplies selectivities assuming columns are **independent**. Real data is correlated:

```sql
-- city and country are strongly correlated; planner assumes independence
SELECT * FROM addresses WHERE city = 'Mumbai' AND country = 'IN';
-- estimate: P(city=Mumbai) × P(country=IN) × rows = 0.01 × 0.15 × 10M = 15,000 rows
-- actual:   ~100,000 rows (almost every Mumbai address is in India)
```

Underestimates lead to nested loops over far more rows than expected — the most common cause of catastrophically slow plans. Fixes:

```sql
CREATE STATISTICS addr_city_country (dependencies, ndistinct, mcv) ON city, country FROM addresses;
ANALYZE addresses;
```

Other common causes: stale statistics after bulk loads (run `ANALYZE` after large changes — autovacuum's analyze may lag), skewed values beyond the MCV list (raise `ALTER TABLE ... ALTER COLUMN ... SET STATISTICS 1000`), functions and expressions with unknown selectivity (expression indexes collect their own statistics), and estimates through many joins compounding errors.

## Reading EXPLAIN ANALYZE

```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT c.name, sum(o.total) AS spent
FROM customers c
JOIN orders o ON o.customer_id = c.id
WHERE c.country = 'IN' AND o.created_at >= '2026-11-01'
GROUP BY c.name
ORDER BY spent DESC
LIMIT 10;
```

```text
Limit  (cost=58231.40..58231.43 rows=10 width=40) (actual time=412.3..412.3 rows=10 loops=1)
  Buffers: shared hit=1820 read=24410
  ->  Sort  (cost=58231.40..58256.10 rows=9880 width=40) (actual time=412.3..412.3 rows=10 loops=1)
        Sort Key: (sum(o.total)) DESC
        Sort Method: top-N heapsort  Memory: 26kB
        ->  HashAggregate  (cost=57820.00..57918.80 rows=9880 width=40) (actual time=405.1..409.8 rows=11734 loops=1)
              Group Key: c.name
              ->  Hash Join  (cost=2210.00..56980.00 rows=168000 width=18) (actual time=21.0..351.7 rows=171245 loops=1)
                    Hash Cond: (o.customer_id = c.id)
                    ->  Seq Scan on orders o  (cost=0.00..52100.00 rows=1120000 width=14) (actual time=0.02..240.1 rows=1131204 loops=1)
                          Filter: (created_at >= '2026-11-01')
                          Rows Removed by Filter: 8868796
                          Buffers: shared hit=310 read=24200
                    ->  Hash  (cost=2010.00..2010.00 rows=15000 width=20) (actual time=20.5..20.5 rows=15210 loops=1)
                          Buckets: 16384  Batches: 1  Memory Usage: 920kB
                          ->  Seq Scan on customers c  (actual time=0.01..17.9 rows=15210 loops=1)
                                Filter: (country = 'IN')
Planning Time: 0.9 ms
Execution Time: 412.6 ms
```

How to read it:

1. **Read inside out**: the deepest nodes run first. Here: scan customers (filter India), build a hash; scan orders; join; aggregate; sort; limit.
2. **Estimated vs actual rows**: `rows=1120000` estimated vs `1131204` actual — good. Large mismatches (10× or more) point to statistics problems.
3. **Time**: `actual time=start..end` in ms, **per loop**; multiply by `loops` for nested nodes.
4. **Where time goes**: the orders scan takes 240 ms of 412 ms and reads 24,200 pages from outside shared buffers, discarding 8.9 million rows (`Rows Removed by Filter`). That is the target.
5. **Fix**: an index on `orders (created_at)` — or, since only November is needed, a BRIN index, or partitioning orders by month (Chapter 7) so the scan touches only one partition. After adding `CREATE INDEX ON orders (created_at) INCLUDE (customer_id, total)`, the plan becomes an index-only scan of ~1.1 M entries and the query takes ~90 ms; aggregating per customer in a materialized summary table would take it to a few ms.

Useful signals in plans:

| Signal | Meaning |
|---|---|
| `Rows Removed by Filter` large | Reading many rows to discard them: index or partition |
| `Sort Method: external merge  Disk: ...` | Sort spilled: more `work_mem`, or an index providing order |
| `Batches: > 1` on Hash | Hash join spilled |
| `Heap Fetches: N` on Index Only Scan | Visibility map out of date: VACUUM |
| Nested Loop with high `loops` and inner seq scan | Missing index on the join key, or row underestimate |
| `Buffers: read=` large | Disk/OS cache reads; working set issue |
| Planning time high | Many partitions or tables, or complex views; prepared statements |

Tools: `explain.dalibo.com` and `explain.depesz.com` visualize plans; `auto_explain` logs plans of slow queries automatically; `pg_stat_statements` shows which queries consume the most total time (fix those first — a 5 ms query run 2 million times a day costs more than a 10-second query run once).

## Parallel query

PostgreSQL can split scans, joins and aggregates across worker processes (`Gather` / `Gather Merge` nodes, `Workers Launched: 4`), controlled by `max_parallel_workers_per_gather`. Parallelism helps large analytical queries; it does not help short OLTP queries and consumes CPU shared with other sessions.

## Subqueries, CTEs and rewrites

- PostgreSQL 12+ inlines non-recursive CTEs that are referenced once (before 12, every `WITH` was an optimization fence; `MATERIALIZED`/`NOT MATERIALIZED` now control it explicitly).
- `NOT IN (subquery)` behaves surprisingly with NULLs (if the subquery returns any NULL, `NOT IN` returns no rows) and plans poorly; use `NOT EXISTS`.
- `OR` across different columns often prevents index use; rewrite as `UNION ALL` of two indexed queries, or rely on bitmap OR scans.
- `OFFSET 100000 LIMIT 20` reads and discards 100,000 rows; use **keyset pagination**: `WHERE (created_at, id) < ($last_created_at, $last_id) ORDER BY created_at DESC, id DESC LIMIT 20`.
- Functions on indexed columns (`WHERE date(created_at) = '2026-12-11'`) prevent index use; write ranges: `created_at >= '2026-12-11' AND created_at < '2026-12-12'`.
- Implicit type casts (`WHERE phone = 9876543210` on a text column) can prevent index use — especially in MySQL, where comparing a string column with a number converts every row.

## Plan stability

Plans change when statistics, data distribution, configuration or versions change. Defences:

- Keep statistics fresh (`ANALYZE` after bulk loads; tune autovacuum analyze thresholds on large tables).
- Monitor query latency per normalized query (`pg_stat_statements`, APM) and alert on regressions.
- Test major upgrades with production-like data and replayed queries.
- PostgreSQL has no built-in hints; extensions (`pg_hint_plan`) exist for emergencies. MySQL and Oracle support optimizer hints and plan baselines; SQL Server has Query Store with plan forcing.

## What comes next

Queries read data; transactions change it safely. Chapter 4 covers how the database guarantees atomicity and durability with the write-ahead log, and how it recovers after a crash.

!!! summary "Chapter summary"
    - Queries pass through parsing, analysis, rewriting, cost-based planning and iterator-style execution; prepared statements can switch to generic plans.
    - Costs come from statistics (MCVs, histograms, distinct counts, correlation) and cost constants (lower `random_page_cost` on SSDs).
    - Nested loop, hash and merge joins suit different sizes and orders; hashes and sorts spill past `work_mem`; join order is chosen by dynamic programming up to 12 tables.
    - Cardinality misestimates (correlated columns, stale stats, skew) cause most bad plans; extended statistics and ANALYZE fix many.
    - Read EXPLAIN (ANALYZE, BUFFERS) inside out; compare estimated vs actual rows; find where time and buffers go; look for rows removed by filters, spills and heap fetches.
    - Rewrite anti-patterns: OFFSET pagination, functions on indexed columns, NOT IN with NULLs, OR across columns, implicit casts.

!!! exercise "Exercises"
    1. Enable `pg_stat_statements` on a test database, run a mixed workload with `pgbench`, and list the top 5 queries by total time.
    2. Create correlated columns (city, country) and show the row misestimate in EXPLAIN; fix it with `CREATE STATISTICS` and compare plans.
    3. Force a hash join to spill by lowering `work_mem` and observe `Batches`; then raise it and compare time.
    4. Replace OFFSET pagination with keyset pagination on a 10-million-row table and compare latency for page 1 and page 5,000.
    5. Turn on `auto_explain` with `log_min_duration = 200ms` and analyze the logged plans of your slowest queries.

!!! quiz "Quiz"
    1. When does the planner choose a nested-loop join, a hash join and a merge join?
    2. A plan shows `rows=1` estimated but 500,000 actual for one step, followed by a nested loop. What happens, and what can fix it?
    3. Why can `LIMIT 10` with `ORDER BY` on an indexed column be very fast, yet slow when combined with a rare filter?
    4. A hash join spills to disk ("Batches: 16"). What does that mean and which setting affects it?
    5. Why can `WHERE id IN (subquery)` and the same query written as a `JOIN` produce different plans?
