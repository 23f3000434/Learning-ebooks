# Database Performance and Query Optimization

## Where we are

Chapter 2 profiled application code. This chapter covers the database, which is usually where backend time goes. It builds on SQL, indexes and transactions from Book 05, Chapters 4–5: finding slow queries with `pg_stat_statements`, reading `EXPLAIN ANALYZE` plans, fixing access patterns (N+1, pagination, over-fetching), sizing pools and avoiding lock contention. Book 21 explains the engine internals.

Ideas this chapter uses:

- **Query plan**: the steps the database chooses to execute a query (scans, joins, sorts), shown with `EXPLAIN`.
- **Sequential scan vs index scan**: reading every row versus using an index to read only matching rows (Book 05, Chapter 5).
- **Row lock**: a lock that makes other transactions wait before changing the same row (Book 05, Chapter 5).

## The problem

In most web backends, the database is where time goes and where scaling limits appear first. A single missing index can make a 2 ms query take 2 seconds; a single N+1 loop can turn one query into five hundred. The good news: database problems are usually **findable and fixable** with a systematic approach.

## First principle: do less work, touch fewer rows, make fewer round trips

Every query optimization reduces one of:

1. **Rows examined** (indexes, better filters, partition pruning).
2. **Data transferred** (select only needed columns, paginate).
3. **Round trips** (batch queries, joins, avoid N+1).
4. **Contention** (shorter transactions, fewer locks).

## Step 1: Find the slow queries

### pg_stat_statements

Enable the extension; it aggregates statistics for every normalized query:

```sql
CREATE EXTENSION IF NOT EXISTS pg_stat_statements;

SELECT query, calls, round(total_exec_time) AS total_ms,
       round(mean_exec_time::numeric, 2) AS mean_ms, rows
FROM pg_stat_statements
ORDER BY total_exec_time DESC
LIMIT 15;
```

Sort by **total time** (frequency × duration) — a 3 ms query called 2 million times matters more than a 2-second query called twice.

Also useful: `log_min_duration_statement = 500` (log queries slower than 500 ms), `auto_explain` (log plans of slow queries), and APM/tracing tools that attribute queries to endpoints.

## Step 2: Read the plan

```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT o.id, o.total_paise, o.created_at
FROM orders o
WHERE o.user_id = '5b0e...' AND o.status = 'paid'
ORDER BY o.created_at DESC
LIMIT 20;
```

What to look for:

| Plan node / sign | Meaning | Typical fix |
|---|---|---|
| `Seq Scan` on a large table with a selective filter | No usable index | Add an index matching the filter (and sort) |
| `Rows Removed by Filter: 980000` | Read many rows to keep few | Better index / composite index |
| `Sort` with `external merge Disk` | Sort spilled to disk | Index that provides order; increase `work_mem` for that query |
| Estimated rows ≪ or ≫ actual rows | Bad statistics → bad plan | `ANALYZE`; extended statistics for correlated columns |
| `Nested Loop` with huge outer row counts | Plan chosen with wrong estimates | Fix statistics; rewrite; ensure join columns are indexed |
| `Buffers: shared read=...` high | Reading from disk, not cache | More memory, smaller working set, better indexes |
| `Bitmap Heap Scan` with many `Heap Blocks` | Many scattered row fetches | Covering index (INCLUDE) or clustering |

### Index recipes

```sql
-- Equality columns first, then range/sort column
CREATE INDEX CONCURRENTLY idx_orders_user_status_created
  ON orders (user_id, status, created_at DESC);

-- Covering index: answer the query from the index alone (Index Only Scan)
CREATE INDEX CONCURRENTLY idx_orders_user_created_cover
  ON orders (user_id, created_at DESC) INCLUDE (total_paise, status);

-- Partial index for a hot subset
CREATE INDEX CONCURRENTLY idx_orders_pending ON orders (created_at) WHERE status = 'pending';

-- Case-insensitive lookups
CREATE INDEX CONCURRENTLY idx_users_email_lower ON users (lower(email));

-- Substring search
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE INDEX CONCURRENTLY idx_products_name_trgm ON products USING gin (name gin_trgm_ops);
```

### Queries that cannot use indexes well

```sql
WHERE lower(email) = $1          -- needs an expression index on lower(email)
WHERE created_at::date = $1      -- rewrite as a range: created_at >= $1 AND created_at < $1 + 1 day
WHERE name LIKE '%shoe%'         -- B-tree cannot help; use trigram GIN or full-text search
WHERE status != 'cancelled'      -- negative conditions are rarely selective
WHERE a = $1 OR b = $2           -- may need two indexes (bitmap OR) or UNION
```

!!! challenge "Checkpoint: read a real plan"
    Take a slow query (or create one on a 1-million-row table with a filter and `ORDER BY ... LIMIT 20`), run `EXPLAIN (ANALYZE, BUFFERS)`, and identify the most expensive node and the estimated versus actual rows. You are ready to continue if you can add an index (or rewrite the query) that removes the sort or the full scan and show the new plan.

## Step 3: Fix access patterns

### N+1 queries

```typescript
// N+1: 1 query for orders + 1 query per order for items
const orders = await db.query("SELECT * FROM orders WHERE user_id = $1 LIMIT 50", [userId]);
for (const o of orders.rows) {
  o.items = (await db.query("SELECT * FROM order_items WHERE order_id = $1", [o.id])).rows;
}

// Fix A: one batched query for all children
const ids = orders.rows.map(o => o.id);
const items = await db.query("SELECT * FROM order_items WHERE order_id = ANY($1)", [ids]);
// group items by order_id in memory

// Fix B: join or aggregate in SQL
SELECT o.*, json_agg(oi.*) AS items
FROM orders o LEFT JOIN order_items oi ON oi.order_id = o.id
WHERE o.user_id = $1
GROUP BY o.id
ORDER BY o.created_at DESC LIMIT 50;
```

In ORMs, use eager loading (`include`, `with`), and in GraphQL, **DataLoader** to batch per request. Detect N+1 by logging query counts per request in development and alerting when a request exceeds a threshold.

### Pagination at depth

`OFFSET 100000 LIMIT 20` makes the database read and discard 100,000 rows. Use **keyset pagination**:

```sql
-- first page
SELECT id, created_at, title FROM posts ORDER BY created_at DESC, id DESC LIMIT 20;
-- next page: continue after the last row seen
SELECT id, created_at, title FROM posts
WHERE (created_at, id) < ($1, $2)
ORDER BY created_at DESC, id DESC LIMIT 20;
```

With an index on `(created_at DESC, id DESC)`, every page costs the same.

### Select only what you need

`SELECT *` transfers unneeded columns (including large text/JSON), prevents index-only scans, and breaks when columns change. Select explicit columns.

### Counting is expensive

`SELECT COUNT(*) FROM orders WHERE ...` on huge tables scans many rows. Options: approximate counts (`pg_class.reltuples`, `EXPLAIN` estimates), cached counters maintained on write, "has more pages" instead of total counts in UIs.

### Batch writes

```sql
-- One statement for many rows instead of 1,000 round trips
INSERT INTO events (user_id, type, at)
SELECT * FROM unnest($1::uuid[], $2::text[], $3::timestamptz[]);
-- or COPY for bulk loads
```

## Step 4: Connections and pooling

PostgreSQL uses one OS process per connection (~5–10 MB each); hundreds of active connections cause context switching and memory pressure. Rules:

- Use a pool in each app instance; size it small (often 10–20). More connections ≠ more throughput — a database with 8 cores does useful work on roughly 2–4× that many active queries at a time.
- Total connections = instances × pool size; keep it well under `max_connections`.
- Use **PgBouncer** (transaction pooling) or managed proxies (RDS Proxy, Supabase Supavisor, Neon pooler) when many instances or serverless functions connect.
- Monitor pool wait time — if requests wait for connections, queries are too slow or held too long (transactions open during external calls!).

## Step 5: Locks and contention

- Keep transactions **short**; never hold one open across network calls to other services.
- Find blocking: `SELECT * FROM pg_stat_activity WHERE wait_event_type = 'Lock';` and `pg_blocking_pids(pid)`.
- Avoid hot rows: a single counter row updated by every request serializes them all → shard the counter (N rows, sum on read) or aggregate asynchronously.
- Use `SELECT ... FOR UPDATE SKIP LOCKED` for worker queues in Postgres.
- Set `lock_timeout` and `statement_timeout` so stuck queries fail fast instead of piling up.

## Step 6: Maintenance and configuration

- **VACUUM and autovacuum**: PostgreSQL's MVCC leaves dead row versions after updates/deletes; autovacuum reclaims them and updates statistics. Tables with heavy updates may need more aggressive autovacuum settings; watch **table bloat** and `n_dead_tup`.
- **Memory settings**: `shared_buffers` (~25% of RAM), `effective_cache_size` (~50–75%), `work_mem` (per sort/hash operation — careful, multiplied by concurrency). Managed services pick sensible defaults.
- **Partitioning** big time-series tables (`PARTITION BY RANGE (created_at)`) for fast deletion of old data (drop a partition) and partition pruning.
- **Read replicas** for read-heavy endpoints, reports and analytics (aware of replication lag).
- **Materialized views** for expensive aggregations refreshed periodically (`REFRESH MATERIALIZED VIEW CONCURRENTLY`).
- Move analytics to an **OLAP** store (ClickHouse, BigQuery, DuckDB on Parquet) when reporting queries compete with transactional traffic.

## A worked example

**Symptom:** `GET /api/orders` p99 = 2.4 s at peak; DB CPU 85%.

1. `pg_stat_statements` top query: `SELECT * FROM orders WHERE user_id = $1 ORDER BY created_at DESC LIMIT 20 OFFSET $2` — 1.2M calls/day, mean 180 ms.
2. `EXPLAIN ANALYZE`: index on `user_id` only → fetches all of the user's orders, sorts them; heavy users have 50,000 orders; deep offsets.
3. Also found: 20 extra queries per request loading items (N+1).
4. Fixes: composite index `(user_id, created_at DESC) INCLUDE (status, total_paise)`; keyset pagination; batched items query with `ANY($1)`; explicit columns.
5. Result: mean query 0.4 ms; endpoint p99 120 ms; DB CPU 30%. Added a CI check counting queries per request in integration tests.

## What comes next

With queries fixed, the remaining costs are in how the service talks to everything else: connections, round trips, payload sizes, caches and concurrency. Chapter 4 covers I/O, network, caching and concurrency optimisations.

!!! summary "Chapter summary"
    - Find expensive queries by total time (pg_stat_statements); read plans with EXPLAIN (ANALYZE, BUFFERS).
    - Index for the access pattern: composite (equality then range/sort), covering, partial, expression, trigram.
    - Eliminate N+1 with batching or joins; use keyset pagination; select needed columns; batch writes.
    - Small pools, poolers for many clients, short transactions, timeouts.
    - Maintain: autovacuum, statistics, partitioning, replicas, materialized views; move analytics to OLAP.

!!! exercise "Exercises"
    1. Load 5M orders with `generate_series`, run the worked example's query, and reproduce the improvement step by step with EXPLAIN ANALYZE.
    2. Write a middleware that counts DB queries per request and logs a warning above 10. Find an N+1 in your code.
    3. Compare OFFSET pagination at page 10,000 with keyset pagination.

!!! quiz "Quiz"
    1. `WHERE lower(email) = $1` does not use the index on `email`. Why, and what are two fixes?
    2. `OFFSET 100000 LIMIT 20` takes 900 ms. Why, and what replaces it?
    3. A plan estimates 10 rows but 2 million are returned, and it chose a nested loop. What is the likely cause, and what command helps?
    4. A report query runs `SELECT *` on a table with a 2 MB JSON column. Give two costs of selecting columns you do not need.
    5. An `UPDATE accounts SET balance = ... WHERE id = 1` is slow at peak but fast alone. What is the likely cause and how do you confirm it?
