# Databases and SQL

## Where we are

Chapter 1 covered APIs. This chapter covers databases and SQL, the most common source of backend interview questions: SQL versus NoSQL, ACID, isolation levels, indexes, query plans, normalisation, transactions, replication and sharding. The source chapters are Book 05, Chapters 4–5, with depth in Books 21 and 22.

Ideas this chapter uses:

- **Index**: a B-tree or similar structure that finds rows without scanning the table (Book 05, Chapter 5).
- **Isolation level**: how much concurrent transactions can see of each other's changes (Book 05, Chapter 4).
- **Replication and sharding**: copying data to more machines, and splitting data across machines (Book 06, Chapter 3).

### Q1. SQL vs NoSQL — how do you choose? [J/M]

Relational databases (PostgreSQL, MySQL) give schemas, joins, transactions and flexible queries — the right default for most applications. NoSQL families fit specific needs: document stores (MongoDB) for flexible nested documents; key-value stores (Redis, DynamoDB) for simple fast lookups at scale; wide-column stores (Cassandra) for huge write-heavy workloads with known query patterns; graph databases for relationship-heavy queries; search engines (Elasticsearch/OpenSearch) for full-text search. Choose by data shape, query patterns, consistency needs and scale — not by fashion.

### Q2. What are ACID properties? [J]

**Atomicity**: all operations in a transaction happen or none do. **Consistency**: transactions move the database from one valid state to another (constraints hold). **Isolation**: concurrent transactions do not see each other's intermediate states (to a degree set by the isolation level). **Durability**: committed data survives crashes (write-ahead log).

### Q3. Explain isolation levels and the anomalies they prevent. [M/S]

| Level | Prevents | Still possible |
|---|---|---|
| Read uncommitted | — | Dirty reads (PostgreSQL treats it as read committed) |
| Read committed (PostgreSQL default) | Dirty reads | Non-repeatable reads, phantoms, lost updates in read-modify-write |
| Repeatable read (PostgreSQL: snapshot isolation) | Non-repeatable reads, phantoms (in PostgreSQL) | Write skew |
| Serializable | All anomalies; behaves like serial execution | Transactions may fail and need retry |

For read-modify-write logic, use atomic updates (`UPDATE ... SET stock = stock - 1 WHERE stock > 0`), row locks (`SELECT ... FOR UPDATE`), optimistic version checks, or serializable isolation with retries.

### Q4. What is an index and how does a B-tree index work? [J/M]

An index is a separate data structure that lets the database find rows without scanning the whole table. A B-tree keeps keys sorted in a balanced tree of pages, so lookups, range queries and ordered scans take O(log n) page reads. Indexes speed up reads but slow down writes and use storage, so index for actual query patterns.

### Q5. How do composite indexes work? What is the left-prefix rule? [M]

An index on `(user_id, created_at)` is sorted by `user_id`, then by `created_at` within each user. It serves queries filtering on `user_id`, or on `user_id` and `created_at` (including ranges and ordering by `created_at`), but not queries filtering only on `created_at`. Put equality columns first, then range or sort columns. A **covering** index includes all columns a query needs (`INCLUDE (...)` in PostgreSQL), enabling index-only scans.

### Q6. How do you find and fix a slow query? [M]

Find it (slow query log, `pg_stat_statements`, APM traces). Run `EXPLAIN (ANALYZE, BUFFERS)` to see the plan: sequential scans on large tables, bad row estimates, nested loops over many rows, sorts spilling to disk. Fixes: add or adjust indexes, rewrite the query (avoid functions on indexed columns, select only needed columns, keyset pagination), update statistics (`ANALYZE`), denormalize or precompute for hot paths, cache results. Measure before and after.

### Q7. What is the N+1 query problem? [J/M]

Loading a list with one query, then running one more query per item to load related data (1 query for 50 orders + 50 queries for customers). Fix with joins, batched `WHERE id IN (...)` queries, ORM eager loading, or DataLoader-style batching in GraphQL.

### Q8. Normalization vs denormalization? [M]

Normalization organizes data to remove redundancy (each fact stored once), preventing update anomalies — the default for transactional systems. Denormalization deliberately duplicates data (cached counts, embedded author names, read models) to make reads faster, at the cost of keeping copies in sync. Normalize first; denormalize specific hot paths with a clear update strategy.

### Q9. Explain database replication. [M]

Copies of data on multiple servers. **Primary–replica** (leader–follower): writes go to the primary; replicas apply its change log and serve reads. Asynchronous replication is fast but replicas lag (stale reads, possible data loss on failover); synchronous replication is safer but slower. Handle replication lag with "read your own writes" (route a user's reads to the primary shortly after they write). Failover promotes a replica when the primary fails.

### Q10. What is sharding and what problems does it bring? [M/S]

Splitting data across multiple databases by a shard key (user ID, tenant ID) so each holds a subset, scaling writes and storage. Strategies: hash-based (even distribution), range-based (efficient ranges, risk of hotspots), directory-based (lookup table). Problems: cross-shard queries and transactions, rebalancing when adding shards (consistent hashing helps), hotspots from skewed keys, and operational complexity. Exhaust vertical scaling, read replicas, caching and partitioning first.

### Q11. What is table partitioning? [M]

Splitting one logical table into physical partitions within the same database (for example by month). Queries filtering by the partition key touch only relevant partitions, and old data can be dropped instantly by detaching a partition. Common for time-series data such as events and logs.

### Q12. How do you run schema migrations without downtime? [M/S]

Make every change backward compatible with the running code and roll out in steps: **expand** (add new nullable column or table), deploy code that writes both old and new, **backfill** in batches, switch reads, then **contract** (remove the old column) in a later deploy. Avoid long locks: create indexes `CONCURRENTLY`, add constraints as `NOT VALID` then validate, avoid rewriting large tables in one transaction.

### Q13. What is connection pooling and why does it matter? [M]

Opening database connections is expensive, and PostgreSQL uses a process per connection, so it handles a limited number well. A pool keeps a set of open connections reused by requests. With many application instances or serverless functions, use an external pooler (PgBouncer, RDS Proxy, provider poolers) to cap total connections. Size pools based on database capacity, not request volume.

### Q14. Write a query: top 3 products by revenue in each category. [M]

```sql
SELECT category, product_id, revenue
FROM (
  SELECT p.category, p.id AS product_id, SUM(oi.quantity * oi.unit_price) AS revenue,
         RANK() OVER (PARTITION BY p.category ORDER BY SUM(oi.quantity * oi.unit_price) DESC) AS rnk
  FROM order_items oi
  JOIN products p ON p.id = oi.product_id
  GROUP BY p.category, p.id
) ranked
WHERE rnk <= 3
ORDER BY category, revenue DESC;
```

Explain window functions (`RANK` vs `ROW_NUMBER` vs `DENSE_RANK` for ties).

### Q15. Explain the difference between `INNER`, `LEFT`, and `FULL` joins, and `WHERE` vs `HAVING`. [J]

`INNER JOIN` returns rows with matches in both tables; `LEFT JOIN` returns all rows from the left table with matches or NULLs; `FULL JOIN` returns all rows from both sides. `WHERE` filters rows before grouping; `HAVING` filters groups after aggregation.

### Q16. How do you prevent SQL injection? [J]

Use parameterized queries or prepared statements (or an ORM/query builder that parameterizes) for all values; never concatenate user input into SQL. For identifiers that cannot be parameterized (sort columns), use allow-lists. Use least-privilege database users as defense in depth.

### Q17. How does PostgreSQL MVCC work, and what is VACUUM? [S]

Multi-version concurrency control: updates create new row versions instead of overwriting; each transaction sees a consistent snapshot based on transaction IDs, so readers do not block writers. Old versions ("dead tuples") remain until **VACUUM** reclaims them; autovacuum runs automatically. Long-running transactions prevent cleanup and cause bloat; tune autovacuum for heavily updated tables.

### Q18. When would you use Redis, and what are its persistence options? [M]

As a cache, session store, rate limiter, queue (lists/streams), pub/sub, leaderboard (sorted sets), distributed lock (with care) and for counters. It is in-memory and single-threaded for commands (fast, atomic operations). Persistence: RDB snapshots and/or AOF (append-only log) with configurable fsync; treat it as a cache unless configured and operated for durability.

### Q19. How do you design a schema for a multi-tenant SaaS? [M/S]

Options: shared tables with `tenant_id` on every row (most common; efficient; enforce with scoped queries and row-level security); schema per tenant (more isolation, harder migrations at scale); database per tenant (strongest isolation, highest cost — for large or regulated customers). Index by `tenant_id` first, include it in unique constraints, and test cross-tenant isolation.

### Q20. How do you implement full-text search? [M]

Start with PostgreSQL full-text search (`tsvector`, GIN index, `websearch_to_tsquery`, ranking) or trigram indexes for fuzzy matching. Move to a search engine (Elasticsearch/OpenSearch, Meilisearch, Typesense) for typo tolerance, facets, relevance tuning and scale — kept in sync from the database via change events or the outbox pattern. For semantic search, add vector embeddings (pgvector) and hybrid ranking.

!!! challenge "Checkpoint: explain a query plan"
    Create a table with 1 million rows, run a query that filters on two columns and sorts by a third with `EXPLAIN ANALYZE`, then add the right composite index and run it again. You are ready to continue if you can explain why the column order of your index matters and quote the before and after times.


## What comes next

Chapter 3 covers the runtime and the techniques around the database: Node.js internals, caching, queues and performance.

!!! quiz "Quiz"
    1. A query filters `WHERE status = 'open' AND created_at > ...` and orders by `created_at`. What composite index would you create and why?
    2. Explain the lost-update problem with an example and two ways to prevent it.
    3. When would you denormalise, and what does it cost?
    4. Why can adding an index make writes slower, and how do you decide whether it is worth it?
    5. Read replicas lag by 2 seconds. What bug can users see, and how do you avoid it?
