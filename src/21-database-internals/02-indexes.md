# Indexes: B+ Trees in Practice, LSM Trees and Specialized Index Types

## Where we are

Chapter 1 showed tables as unordered heaps of pages. This chapter covers indexes: B+ trees in PostgreSQL and InnoDB (applying Book 20, Chapter 4), LSM trees used by write-heavy engines, hash indexes, and specialised PostgreSQL index types (GIN, GiST, BRIN, partial and expression indexes). Every index speeds up some reads and costs every write.

Ideas this chapter uses:

- **B+ tree**: a high-fan-out tree with all values in linked leaves (Book 20, Chapter 4).
- **Write amplification**: writing more bytes than the logical change (Book 16, Chapter 7).
- **Selectivity**: the fraction of rows a condition matches; low fractions make indexes useful.

## The problem

Adding one index turns a 4-second query into 2 milliseconds. Adding the wrong ten indexes makes every insert five times slower and doubles the database size, while queries still do not use them. Write-heavy systems (event logs, IoT, messaging) hit a wall with B-tree databases and move to LSM-based stores. Choosing indexes well requires knowing what each structure does on disk.

## First principle: an index is a second, sorted copy of some columns plus a pointer to the row, maintained on every write — it helps reads that match its order and costs every write

## B+ tree indexes in PostgreSQL and InnoDB

Book 20, Chapter 4 covered the structure: page-sized nodes, fan-out in the hundreds, all entries in linked leaves. A B+ tree index on `(customer_id, created_at)` stores entries sorted by `customer_id`, then `created_at`:

```text
leaf pages (sorted):
(41, 2026-11-30) → (12,3)
(42, 2026-01-04) → (88,1)
(42, 2026-03-17) → (12,9)
(42, 2026-12-01) → (301,4)
(43, 2026-02-02) → (77,2)
```

What this index can do — **leftmost prefix** rule:

| Query | Uses the index? |
|---|---|
| `WHERE customer_id = 42` | Yes: seek to the first 42, scan forward |
| `WHERE customer_id = 42 AND created_at > '2026-03-01'` | Yes: seek directly to (42, 2026-03-01) |
| `WHERE customer_id = 42 ORDER BY created_at DESC LIMIT 10` | Yes, **no sort needed**: read the range backwards, stop after 10 |
| `WHERE customer_id IN (41, 42)` | Yes: two seeks |
| `WHERE created_at > '2026-03-01'` | Not efficiently: the column is second; needs a full index scan (PostgreSQL 18 can use **skip scan** when the first column has few distinct values; MySQL 8 has skip scan too) |
| `WHERE customer_id > 40 AND created_at = '2026-03-17'` | Only the first column's range narrows the scan; the second is checked per entry |

Rule for composite index column order: **equality columns first, then range or sort columns**.

### Index scans, index-only scans and bitmap scans (PostgreSQL)

| Plan node | How it works | When |
|---|---|---|
| Index Scan | Walk the index, fetch each matching row from the heap | Few rows (high selectivity) |
| **Index Only Scan** | Answer from the index alone, if the visibility map says the page is all-visible | Index contains all needed columns |
| Bitmap Index Scan + Bitmap Heap Scan | Collect matching TIDs into a bitmap, sort by page, read each heap page once; can combine several indexes with AND/OR | Medium selectivity (hundreds to many thousands of rows) |
| Seq Scan | Read the whole table sequentially | Large fraction of rows, or no usable index |

Why the database sometimes ignores your index: fetching 30% of a table through an index means random heap reads for each row; a sequential scan of the whole table is cheaper. The planner estimates this from statistics (Chapter 3).

### Covering indexes

```sql
CREATE INDEX orders_customer_created_inc ON orders (customer_id, created_at) INCLUDE (status, total);
-- SELECT created_at, status, total FROM orders WHERE customer_id = 42 ORDER BY created_at DESC LIMIT 20;
--   → Index Only Scan, no heap access (if the visibility map is up to date — VACUUM matters, Chapter 7)
```

In InnoDB, every secondary index implicitly includes the primary key, and a query satisfied by the secondary index alone is "Using index" in `EXPLAIN`.

### Partial and expression indexes

```sql
-- index only the rows queries actually look for: tiny and fast
CREATE INDEX orders_pending ON orders (created_at) WHERE status = 'pending';

-- index an expression to support case-insensitive lookups
CREATE INDEX users_email_lower ON users (lower(email));
SELECT * FROM users WHERE lower(email) = 'asha@example.com';   -- uses it; WHERE email ILIKE ... does not

-- enforce uniqueness only among active rows (soft deletes)
CREATE UNIQUE INDEX users_email_active ON users (lower(email)) WHERE deleted_at IS NULL;
```

### The cost of indexes

Every insert writes one entry per index; every update of an indexed column (and, without HOT, any update) writes new entries; deletes leave entries to clean up. Measured effect on a table with 10 indexes vs 2: inserts typically 3–5× slower, more WAL, more replication traffic, more cache pressure.

Find unused indexes and remove them:

```sql
SELECT schemaname, relname, indexrelname, idx_scan, pg_size_pretty(pg_relation_size(indexrelid)) AS size
FROM pg_stat_user_indexes
WHERE idx_scan = 0 AND indexrelname NOT LIKE '%_pkey'
ORDER BY pg_relation_size(indexrelid) DESC;
```

(Check all replicas before dropping — an index unused on the primary may serve read queries on replicas.)

### Building indexes on live tables

`CREATE INDEX` blocks writes for its duration. On production tables use **`CREATE INDEX CONCURRENTLY`** (PostgreSQL; slower, two table scans, cannot run in a transaction, leaves an `INVALID` index if it fails — drop and retry) or online DDL in MySQL (`ALGORITHM=INPLACE, LOCK=NONE`) / tools like gh-ost and pt-online-schema-change.

### Page splits and index bloat

Inserting into a full leaf page splits it into two half-full pages. Random insert order (UUIDv4) causes splits everywhere, leaving pages ~50–70% full and increasing index size and cache footprint; sequential keys fill pages densely (PostgreSQL and InnoDB optimize the rightmost split). Deleting rows leaves empty space in index pages; PostgreSQL 13+ deduplicates repeated keys in B-trees and 14+ removes some dead entries eagerly ("bottom-up deletion"), but heavily churned indexes still bloat — `REINDEX CONCURRENTLY` rebuilds them online.

!!! challenge "Checkpoint: an index-only scan"
    Create a table of orders, then an index on `(customer_id, created_at) INCLUDE (total)`, and run `EXPLAIN (ANALYZE, BUFFERS)` on a query selecting `created_at, total` for one customer. Run `VACUUM` and repeat. You are ready to continue if the plan shows an Index Only Scan with `Heap Fetches: 0` after vacuum, and you can explain the visibility map's role.

## LSM trees

**Log-structured merge trees** optimize writes by never updating data in place.

```text
write ──► WAL (sequential, for durability)
      └─► memtable (in-memory sorted structure, e.g., skip list)  ── full (e.g., 64 MB) ──►
          flush as immutable SSTable to L0
          background compaction merges SSTables into larger, non-overlapping files at L1, L2, ... (each level ~10× larger)

read ──► memtable → immutable memtables → L0 files (may overlap) → L1 → L2 ...
         each SSTable has a Bloom filter and a sparse index; block cache caches data blocks
```

An **SSTable** (sorted string table) is a file of sorted key–value pairs in blocks (e.g., 4–64 KB, compressed), with an index block and a Bloom filter. Deletes write **tombstones**; the key disappears only when compaction merges the tombstone with older versions down to the last level.

Used by RocksDB (embedded in MySQL's MyRocks, CockroachDB until it moved to Pebble, TiKV, Kafka Streams state stores, Flink state backend), LevelDB, Cassandra, ScyllaDB, HBase, Bigtable, InfluxDB (TSM), and many key-value stores.

### Compaction strategies

| Strategy | How | Trade-off |
|---|---|---|
| **Leveled** (RocksDB default, LevelDB) | Each level is one sorted run of non-overlapping files; compaction merges a file into the overlapping files of the next level | Lower space and read amplification; higher write amplification (~10–30×) |
| **Size-tiered** (Cassandra default STCS, RocksDB universal) | Merge several similar-sized files together | Lower write amplification; higher space (temporarily 2×) and read amplification |
| Time-window (Cassandra TWCS) | Compact within time windows; drop whole windows on TTL expiry | Time series with TTLs |

### The amplification trade-off

| Metric | Definition | B+ tree | LSM (leveled) |
|---|---|---|---|
| Write amplification | Bytes written to disk per byte of user data | Page writes (8–16 KB per small update, plus WAL and full-page writes) | Rewrites during compaction (~10–30×) but sequential |
| Read amplification | Pages/files read per lookup | 1 path of 3–4 pages (mostly cached) | Several levels; Bloom filters reduce it to ~1 data read for point lookups |
| Space amplification | Disk used / logical data | Fragmentation, fill factor, dead tuples | Obsolete versions awaiting compaction (~1.1× leveled, up to 2× tiered) |

No structure minimizes all three (the **RUM conjecture**: read, update, memory overheads). Rules of thumb:

- **B+ trees** (PostgreSQL, InnoDB): read-heavy and mixed OLTP, range scans, predictable read latency.
- **LSM** (RocksDB, Cassandra): write-heavy workloads, large datasets on SSDs, high ingest rates (event logs, metrics, messaging, feature stores), better compression (immutable files compress well — MyRocks at Meta used about half the space of InnoDB for the same data).
- LSM pitfalls: **compaction debt** (ingest faster than compaction → L0 file buildup → write stalls), read latency spikes from compaction I/O, tombstone-heavy workloads (Cassandra queries scanning millions of tombstones time out; deletes in "queue-like" tables are an anti-pattern).

## Hash indexes

Map hash(key) to entries; O(1) equality lookups, no ranges or ordering. PostgreSQL hash indexes are WAL-logged and crash-safe since version 10 and smaller than B-trees for long keys, but B-trees are usually good enough. In-memory databases and key-value stores (Redis, Memcached, Bitcask-style stores) use hash tables as the primary index. InnoDB builds an **adaptive hash index** automatically for hot B-tree pages.

## Specialized PostgreSQL index types

| Index | Structure | Use |
|---|---|---|
| **GIN** (generalized inverted index) | Inverted index: element → list of rows | `jsonb` containment (`@>`), arrays (`&&`), full-text search (`tsvector @@ tsquery`), trigram search (`pg_trgm`) |
| **GiST** (generalized search tree) | Balanced tree of bounding predicates | Geometry/PostGIS, ranges, exclusion constraints, nearest-neighbour (`ORDER BY location <-> point`), full text |
| **SP-GiST** | Space-partitioned trees (quadtrees, radix trees) | IP addresses (`inet`), phone prefixes, points |
| **BRIN** (block range index) | Min/max per range of pages (e.g., 128 pages) | Huge append-only tables naturally ordered by a column (timestamps): a few KB index for a TB table |
| **Bloom** (extension) | Bloom filter per row signature | Equality on arbitrary combinations of many columns |
| **pgvector HNSW / IVFFlat** | ANN indexes (Book 20, Chapter 8) | Embedding similarity search |

```sql
-- JSONB: find orders with a given attribute
CREATE INDEX orders_attrs_gin ON orders USING gin (attributes jsonb_path_ops);
SELECT id FROM orders WHERE attributes @> '{"gift": true}';

-- substring search with trigrams (LIKE '%term%' cannot use a B-tree)
CREATE EXTENSION pg_trgm;
CREATE INDEX products_name_trgm ON products USING gin (name gin_trgm_ops);
SELECT * FROM products WHERE name ILIKE '%wireless%';

-- BRIN on a 2 TB append-only events table: index is ~1 MB
CREATE INDEX events_created_brin ON events USING brin (created_at);
```

GIN indexes are expensive to update (each row adds many entries); PostgreSQL buffers new entries in a "pending list" (`fastupdate`) merged later, which can make some inserts or queries suddenly slow — tune `gin_pending_list_limit` or disable `fastupdate` for latency-sensitive workloads.

## Full-text search internals

A search engine's **inverted index** maps each term to a **posting list** of document IDs (and positions), sorted and compressed (delta encoding + variable-byte or bit-packing — PForDelta, Roaring). A query intersects posting lists (`wireless AND headphones`) using galloping search over sorted lists, then **ranks** results with BM25 (term frequency, inverse document frequency, length normalization). Lucene (Elasticsearch, OpenSearch, Solr) writes immutable **segments** and merges them in the background — the same log-structured idea as LSM trees. PostgreSQL's built-in full-text search (GIN over `tsvector`) handles moderate needs; dedicated engines add relevance tuning, faceting, typo tolerance and horizontal scaling.

## Choosing indexes: a procedure

1. Collect the real query workload (`pg_stat_statements` sorted by total time; slow query logs).
2. For each expensive query, read `EXPLAIN (ANALYZE, BUFFERS)` (Chapter 3).
3. Design composite indexes: equality columns → range/sort columns → `INCLUDE` columns for index-only scans.
4. Prefer one well-designed composite index over several single-column ones.
5. Use partial indexes for skewed predicates (`status = 'pending'`).
6. Verify improvement with the same `EXPLAIN`, then monitor write latency and index usage.
7. Periodically remove unused and duplicate indexes (an index on `(a)` is redundant with `(a, b)` for most queries).

## What comes next

Indexes provide access paths; the query planner decides which to use. Chapter 3 covers how SQL becomes a plan, how joins are executed, and how to read EXPLAIN output to fix slow queries.

!!! summary "Chapter summary"
    - B+ tree indexes follow the leftmost-prefix rule: equality columns first, then range/sort columns; they can satisfy ORDER BY and LIMIT without sorting.
    - PostgreSQL chooses between index, index-only, bitmap and sequential scans by estimated selectivity; covering, partial and expression indexes target real queries.
    - Every index costs writes, WAL, cache and space; find unused ones; build concurrently; random keys cause splits and bloat.
    - LSM trees (memtable, SSTables, Bloom filters, compaction) trade compaction write amplification for sequential, high-throughput writes and good compression; watch compaction debt and tombstones.
    - Hash, GIN, GiST, SP-GiST, BRIN, Bloom and vector indexes serve JSON, text, geometry, ranges, huge append-only tables and embeddings.
    - Inverted indexes with compressed posting lists and BM25 ranking power full-text search.

!!! exercise "Exercises"
    1. Create a 10-million-row orders table; time `WHERE customer_id = ? ORDER BY created_at DESC LIMIT 20` with no index, an index on `customer_id`, and a composite index; read each plan.
    2. Build an index-only scan with `INCLUDE`, then update many rows and observe how heap fetches increase until VACUUM runs.
    3. Compare a B-tree and a BRIN index on a 100-million-row time-ordered table: size, build time and query time for a one-day range.
    4. Use RocksDB's `db_bench` to compare `fillrandom` with leveled and universal compaction; record write amplification from the statistics output.
    5. Find unused and duplicate indexes in a real database you have access to (read-only), and estimate the space and write cost they add.

!!! quiz "Quiz"
    1. A table has 8 indexes and receives heavy inserts. What does each insert cost, and how do you find unused indexes?
    2. Why do LSM trees accept writes faster than B+ trees, and what do they pay for it?
    3. When would you use a BRIN index, and why is it so small?
    4. A query filters `WHERE lower(email) = $1`. Why does an index on `email` not help, and what does?
    5. Why can a partial index `WHERE status = 'pending'` be much better than a full index on `status`?
