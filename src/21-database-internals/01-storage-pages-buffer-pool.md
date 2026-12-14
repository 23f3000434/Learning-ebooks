# Storage: Pages, Rows, Heap Files and the Buffer Pool

## Where we are

Book 20 covered data structures and algorithms one at a time. A relational database combines many of them into one system: B+ trees, hash tables, heaps, sorting, logs and caches, built on the storage hardware of Book 16 and the file systems of Book 17. Book 05, Chapters 4–5 taught you to use PostgreSQL. This book explains how it works inside, so you can predict performance, read query plans and operate it safely. It starts with how data sits on disk and in memory.

How this book is built:

- Chapter 1: pages, rows, heap files and the buffer pool.
- Chapter 2: indexes (B+ trees, LSM trees and specialised types).
- Chapter 3: query processing, joins and EXPLAIN.
- Chapter 4: transactions, the write-ahead log and crash recovery.
- Chapter 5: isolation levels, locking and MVCC.
- Chapter 6: replication, failover, backups and partitioning.
- Chapter 7: operating PostgreSQL in production.
- Chapter 8: columnar, key-value, document, time-series and distributed SQL engines.

Ideas this chapter uses:

- **Page**: a fixed-size block (8 KB in PostgreSQL, 16 KB in InnoDB) that is the unit of disk I/O (Book 17, Chapter 5).
- **Page cache**: the kernel's in-memory cache of file data (Book 17, Chapter 4).
- **Cache hit ratio**: the fraction of reads served from memory (Book 06, Chapter 2).

## The problem

A table with 50 million rows is 40 GB on disk though the data "should" be 8 GB. A query that reads 100 rows by primary key is fast, and a similar query that reads 100 rows by a different column takes seconds. A server with 64 GB of RAM performs well until the working set grows past ~50 GB, and then latency jumps tenfold. Explaining these requires knowing how a database lays rows out on disk and caches them in memory.

This book uses **PostgreSQL** as the main example (open source, well documented, widely used) and compares with **MySQL/InnoDB** and others where they differ.

## First principle: databases read and write fixed-size pages, cache them in a buffer pool, and every design choice aims to touch fewer pages

Storage devices transfer blocks, not bytes, and random access costs far more than sequential (Book 16, Chapter 7):

| Device | Random 4 KB read | Sequential throughput |
|---|---|---|
| RAM | ~0.1 µs | 10–50 GB/s |
| NVMe SSD | ~20–100 µs | 3–7 GB/s |
| Cloud network block storage (EBS gp3) | ~0.5–1 ms | 125–1,000 MB/s (provisioned) |
| HDD | ~5–10 ms | 150–250 MB/s |

So databases organize everything in **pages** (PostgreSQL: 8 KB; InnoDB: 16 KB; SQLite: 4 KB default; Oracle: 8 KB default) and measure query cost in pages read.

## Where PostgreSQL keeps data

```text
$ psql -c "SHOW data_directory"
 /var/lib/postgresql/17/main

$ psql -c "SELECT pg_relation_filepath('orders')"
 base/16384/24601            ← database OID 16384, table file 24601

$ ls -l /var/lib/postgresql/17/main/base/16384/24601*
24601        1073741824     ← main data, split into 1 GB segment files (24601, 24601.1, ...)
24601_fsm        262144     ← free space map: which pages have room
24601_vm          32768     ← visibility map: pages where all rows are visible to everyone
```

Each table and each index is a separate set of files, made of 8 KB pages numbered from 0.

!!! challenge "Checkpoint: measure real row sizes"
    In PostgreSQL, create a table with an `id bigint`, a `created_at timestamptz` and a `status text`, insert 1 million rows, and check `pg_relation_size`, `pg_column_size(t.*)` for a sample row, and the number of pages. You are ready to continue if you can explain the gap between the "raw" data size and the table size using the row header, alignment and page overhead.

## Inside a page

A PostgreSQL heap page (InnoDB's is similar in spirit):

```text
┌──────────────────────────────────────────────────────────────┐
│ page header (24 bytes): LSN of last change, checksum, free   │
│ space pointers (pd_lower, pd_upper), flags                   │
├──────────────────────────────────────────────────────────────┤
│ line pointers (item IDs): 4 bytes each → offset+length of    │
│ each tuple; grow downward from the header ─────►             │
│                                                              │
│                    free space                                │
│                                                              │
│              ◄───── tuples grow upward from the end          │
│  tuple 3 │ tuple 2 │ tuple 1                                 │
├──────────────────────────────────────────────────────────────┤
│ special space (used by index pages)                          │
└──────────────────────────────────────────────────────────────┘
```

A row is addressed by its **TID (ctid)**: `(page number, line pointer index)`. Indexes store TIDs. The line pointer indirection lets the database move a tuple within the page (compaction) without changing its TID.

```sql
SELECT ctid, id, status FROM orders LIMIT 3;
--  ctid  | id |  status
-- (0,1)  |  1 | shipped
-- (0,2)  |  2 | pending
-- (0,3)  |  3 | shipped
```

You can inspect pages directly with the `pageinspect` extension:

```sql
CREATE EXTENSION pageinspect;
SELECT lp, lp_off, lp_len, t_xmin, t_xmax, t_ctid
FROM heap_page_items(get_raw_page('orders', 0)) LIMIT 3;
--  lp | lp_off | lp_len | t_xmin | t_xmax | t_ctid
--   1 |   8104 |     88 |    741 |      0 | (0,1)
--   2 |   8016 |     88 |    741 |    815 | (0,4)     ← updated by transaction 815; new version at (0,4)
--   3 |   7928 |     88 |    741 |      0 | (0,3)
```

`t_xmin` and `t_xmax` are the transaction IDs that created and deleted (or replaced) each row version — the basis of MVCC (Chapter 5).

## Row (tuple) format and real row sizes

Each PostgreSQL tuple has a **23-byte header** (padded to 24) plus a null bitmap, plus the column data with **alignment padding**: an 8-byte `bigint` must start at a multiple of 8 bytes.

Column order matters:

```sql
CREATE TABLE t1 (a boolean, b bigint, c boolean, d bigint);   -- 1 + 7 pad + 8 + 1 + 7 pad + 8 = 32 bytes data
CREATE TABLE t2 (b bigint, d bigint, a boolean, c boolean);   -- 8 + 8 + 1 + 1 = 18 bytes data
```

With the 24-byte header, each tuple is padded to a multiple of 8 bytes (t1: 24 + 32 = 56; t2: 24 + 18 = 42 → 48), plus a 4-byte line pointer: ~60 bytes vs ~52 bytes per row. At 1 billion rows, the difference is ~8 GB. Ordering columns from largest to smallest fixed-width types reduces padding.

Real overhead: a table of 50 million rows with ~40 bytes of "actual data" per row occupies roughly 50M × (24 + 4 + 40 + padding) ≈ 3.5–4 GB before indexes, dead tuples (Chapter 7) and fill factor. Indexes often equal or exceed table size.

### Large values: TOAST

Rows must fit in a page. Values larger than ~2 KB are **compressed** (pglz or lz4) and, if still large, moved **out of line** to a separate TOAST table in ~2 KB chunks, leaving an 18-byte pointer in the row. Consequences:

- `SELECT *` on a table with large JSON or text columns fetches TOAST chunks for every row — select only needed columns.
- Updating any column of a row normally writes a new row version, but unchanged TOASTed values are **not** copied (the pointer is reused).
- `lz4` compression (`ALTER TABLE ... ALTER COLUMN body SET COMPRESSION lz4`) is much faster than the default pglz.

InnoDB stores large `TEXT`/`BLOB`/`JSON` values off-page similarly (DYNAMIC row format), keeping a 20-byte pointer.

## Heap tables vs clustered indexes

| | PostgreSQL (heap) | MySQL InnoDB (clustered index) |
|---|---|---|
| Where rows live | Unordered heap file; new rows go wherever there is space | **Inside the primary key B+ tree leaves**, sorted by primary key |
| Secondary index entries point to | TID (physical location) | **Primary key value** |
| Lookup by secondary index | Index → heap page | Secondary index → primary key → primary index (two B-tree descents) |
| Range scan by primary key | Random heap reads unless correlated (use `CLUSTER` once) | Sequential leaf reads — very efficient |
| Primary key choice | Less critical for layout | **Critical**: random UUIDv4 keys cause page splits and fragmentation across the whole table; big keys bloat every secondary index |

SQL Server and Oracle offer both (clustered tables / index-organized tables). SQLite tables are B-trees keyed by `rowid` (or the primary key with `WITHOUT ROWID`).

The practical lesson for InnoDB: use a short, monotonically increasing primary key (`BIGINT AUTO_INCREMENT` or UUIDv7 stored as `BINARY(16)`), never a random UUID string `CHAR(36)` — which is 36 bytes (more with utf8mb4) in every secondary index entry and inserts randomly.

## Fill factor and HOT updates

PostgreSQL's `fillfactor` (default 100% for tables) leaves free space in each page for future updates. When an update does not change any indexed column and the new version fits in the **same page**, PostgreSQL performs a **HOT (heap-only tuple) update**: no index entries are written, and the old version is pruned cheaply.

```sql
ALTER TABLE sessions SET (fillfactor = 80);       -- leave 20% free for HOT updates on a frequently updated table
SELECT relname, n_tup_upd, n_tup_hot_upd,
       round(100.0 * n_tup_hot_upd / nullif(n_tup_upd, 0), 1) AS hot_pct
FROM pg_stat_user_tables ORDER BY n_tup_upd DESC LIMIT 5;
```

A low HOT percentage on a heavily updated table means every update writes to every index — a common source of write amplification. Fixes: lower fillfactor, avoid indexing frequently updated columns (e.g., `updated_at`, counters) unless necessary.

## The buffer pool

The **buffer pool** (PostgreSQL: `shared_buffers`; InnoDB: `innodb_buffer_pool_size`) caches pages in memory. Every page access goes through it:

1. Look up the page by (file, page number) in a hash table.
2. **Hit**: pin the page and use it.
3. **Miss**: choose a victim page to evict (writing it first if dirty), read the requested page from the OS/disk, insert it.

Replacement policies:

| Database | Policy |
|---|---|
| PostgreSQL | **Clock sweep** (approximate LRU with usage counts up to 5); large sequential scans use a small **ring buffer** so they do not flush the cache |
| InnoDB | LRU split into "young" and "old" sublists; newly read pages enter the old sublist and are promoted only if accessed again after `innodb_old_blocks_time` (1 s) — scan resistance |
| Others | LRU-K, 2Q, ARC — all designed to resist one-off scans |

PostgreSQL also relies on the **OS page cache** (double buffering): typical settings are `shared_buffers` ≈ 25% of RAM and `effective_cache_size` ≈ 50–75% of RAM (a planner hint, not an allocation). InnoDB uses `O_DIRECT` and sizes its buffer pool at 50–75% of RAM on a dedicated server.

### Measuring cache effectiveness

```sql
-- PostgreSQL: buffer hits vs reads per table
SELECT relname, heap_blks_hit, heap_blks_read,
       round(100.0 * heap_blks_hit / nullif(heap_blks_hit + heap_blks_read, 0), 2) AS hit_pct
FROM pg_statio_user_tables ORDER BY heap_blks_read DESC LIMIT 5;

-- per query: buffers touched
EXPLAIN (ANALYZE, BUFFERS) SELECT * FROM orders WHERE customer_id = 42;
--   Buffers: shared hit=12 read=3      ← 12 pages from shared_buffers, 3 from the OS/disk
```

`read` here means "not in shared_buffers" — it may still come from the OS page cache (fast) or from disk (slow); `track_io_timing = on` shows the time spent.

The **working set** principle: performance is good while frequently accessed pages fit in memory; when they stop fitting, every query starts paying disk latency, and throughput can drop by an order of magnitude — not gradually. Monitor hit ratios and disk read rates, and size memory (or shrink the working set with better indexes, partitioning and archiving) before you reach that cliff.

## Dirty pages and writes

Modifications change pages **in memory**, marking them dirty; they are written to data files later (by the background writer and **checkpoints**). Durability comes from the **write-ahead log** (Chapter 4), not from writing data pages immediately. This is why databases can commit thousands of transactions per second with random updates: each commit only needs a sequential WAL flush.

## Free space management

- PostgreSQL's **free space map** records approximate free space per page so inserts can reuse space left by vacuumed dead tuples.
- Space freed inside a table is reused by that table but usually **not returned to the OS** (except trailing empty pages truncated by VACUUM). Returning it requires rewriting the table: `VACUUM FULL` (exclusive lock), `CLUSTER`, or online tools like **pg_repack** / **pg_squeeze**.
- InnoDB similarly keeps freed pages in its tablespace; `OPTIMIZE TABLE` rebuilds it (online for InnoDB with some locking).

## Page checksums and torn pages

A crash in the middle of writing an 8 KB page to a device with 4 KB atomic writes can leave a **torn page** (half old, half new). PostgreSQL protects against this with **full-page writes**: the first modification of a page after each checkpoint logs the entire page image in the WAL, so recovery can restore it. InnoDB uses the **doublewrite buffer** for the same purpose. Data checksums (`initdb --data-checksums`, default since PostgreSQL 18) detect silent corruption from storage.

## What comes next

A table is a heap of pages with no order, so finding one row means scanning all of them. Chapter 2 covers indexes: B+ trees, LSM trees and specialised index types, and what each costs on writes.

!!! summary "Chapter summary"
    - Databases read and write fixed pages (PostgreSQL 8 KB, InnoDB 16 KB) because storage favours block and sequential access; query cost is measured in pages.
    - PostgreSQL tables are heap files of slotted pages; rows are addressed by TIDs; `pageinspect` shows tuple headers with xmin/xmax.
    - Tuple headers and alignment padding make rows much larger than raw data; column order matters; large values are compressed and TOASTed.
    - Heap tables (PostgreSQL) vs clustered indexes (InnoDB) change how lookups, range scans and primary key choices behave.
    - Fillfactor enables HOT updates that skip index writes.
    - The buffer pool caches pages with scan-resistant replacement; measure hits and reads; performance falls off a cliff when the working set exceeds memory.
    - Writes dirty pages in memory, with durability from the WAL; full-page writes or doublewrite buffers protect against torn pages.

!!! exercise "Exercises"
    1. Create two tables with the same columns in different orders (t1 and t2 above), insert 10 million rows into each, and compare `pg_total_relation_size`.
    2. Use `pageinspect` to view a page before and after updating a row; identify the old and new versions and their xmin/xmax.
    3. Measure the HOT update ratio for a table with fillfactor 100 vs 80 under an update-heavy workload (`pgbench` custom script).
    4. Run a query with `EXPLAIN (ANALYZE, BUFFERS)` twice (cold and warm cache) and explain the differences in `shared hit` and `read`.
    5. In MySQL, load 10 million rows into tables with `BIGINT AUTO_INCREMENT` and with random `CHAR(36)` UUID primary keys; compare load time and table plus index size.

!!! quiz "Quiz"
    1. A query reads 10,000 rows scattered randomly across a 50 GB table. Why can it be slower than reading 1 million rows stored together?
    2. What is the difference between a heap table (PostgreSQL) and a clustered index (InnoDB) for primary-key lookups and secondary indexes?
    3. What does `shared_buffers` control, and why is it usually set to about 25% of RAM rather than 80%?
    4. What is a HOT update, and how does fill factor help it?
    5. Why does a `SELECT *` on a table with large `text` columns not necessarily read those values from the main table pages?
