# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## Storage: Pages, Rows, Heap Files and the Buffer Pool

**Checkpoint.** Each row has a 23-byte header plus alignment padding, and each page has a header and line pointers.

1. Random rows each need a different page (10,000 random page reads), while 1 million contiguous rows may fit in a few thousand pages read sequentially.
2. In a heap, the primary key is a separate index pointing to row locations; in InnoDB, rows are stored inside the primary-key B+ tree, so PK lookups find the row directly, but secondary indexes store the primary key and need a second lookup.
3. The size of PostgreSQL's own buffer pool. PostgreSQL also relies on the OS page cache, so a moderate setting avoids caching the same pages twice and leaves memory for queries and connections.
4. A heap-only tuple update puts the new row version on the same page and skips index updates when no indexed column changed. A lower fill factor leaves space on pages for these updates.
5. Large values are compressed and moved to a separate TOAST table, and they are fetched only when the column is actually needed.

## Indexes: B+ Trees in Practice, LSM Trees and Specialized Index Types

**Checkpoint.** Index-only scans skip the heap only for pages marked all-visible in the visibility map, which VACUUM maintains.

1. Each insert updates all 8 B+ trees (random page writes and WAL). `pg_stat_user_indexes` shows indexes with `idx_scan = 0`.
2. They append writes sequentially to memory and to sorted files, avoiding in-place random page updates; reads must check several levels and files, and background compaction rewrites data repeatedly.
3. For huge tables where the column's values follow physical order (such as time-ordered append-only data); it stores only min and max per range of pages.
4. The index stores `email`, not `lower(email)`. Create an expression index on `lower(email)` (or use the `citext` type).
5. It indexes only the few pending rows, so it is small, fast and cheap to maintain, while the common values are never looked up through it.

## Query Processing: Parsing, Planning, Joins and Reading EXPLAIN

**Checkpoint.** Without extended statistics, the planner assumes columns are independent and underestimates correlated filters.

1. Nested loop: small outer input and an indexed inner lookup. Hash join: larger unsorted inputs with equality conditions. Merge join: both inputs already sorted (or cheaply sortable) on the join key.
2. The nested loop runs the inner side 500,000 times instead of once, which is very slow. Fix statistics (`ANALYZE`, higher statistics targets, extended statistics) or rewrite the query.
3. The planner walks the index in order expecting to find 10 matches quickly; with a rare filter it may scan most of the index before finding them. A composite index on (filter column, sort column) fixes it.
4. The hash table did not fit in `work_mem`, so it was split into batches written to temporary files. Increase `work_mem` for that query or reduce the input.
5. The planner may transform them differently (semi-join versus join with duplicates); semantics differ when the subquery returns duplicates, so not all rewrites are equivalent.

## Transactions, the Write-Ahead Log and Crash Recovery

**Checkpoint.** With asynchronous commit, transactions committed in roughly the last few hundred milliseconds can be lost in a crash, but the database stays consistent.

1. A change's log record must reach stable storage before the data page containing the change. After a crash, the log can redo any change whose page was not written, so pages can be written later in the background.
2. It starts from the last checkpoint's redo point and replays WAL records to bring pages up to date; uncommitted transactions remain invisible because their IDs are not marked committed (no undo needed with MVCC).
3. Frequent checkpoints write dirty pages often and trigger more full-page writes; rare checkpoints leave more WAL to replay, lengthening recovery.
4. The first change to a page after a checkpoint logs the whole page, so a page partly written during a crash (torn page) can be restored.
5. Restoring the database to any moment in time. It needs a base backup and a continuous archive of WAL since that backup.

## Isolation Levels, Locking and MVCC

**Checkpoint.** Write skew happens because each transaction reads data the other changes, but they write different rows, so no row conflict is detected.

1. Each statement sees a new snapshot, so repeating a query in one transaction can return different results (non-repeatable reads and phantoms).
2. Each version has `xmin` (creating transaction) and `xmax` (deleting or updating transaction); a version is visible if `xmin` committed before the snapshot and `xmax` is absent, aborted or not yet visible to the snapshot.
3. Updates and deletes leave dead versions that must be removed. A long transaction holds back the cleanup horizon, so dead rows accumulate (bloat) across the whole database.
4. It waits for the first to finish; if the first commits, the second fails with a serialisation error and must retry.
5. For job queues: multiple workers each claim different rows without waiting for rows locked by others.

## Replication, Failover, Backups and Partitioning

**Checkpoint.** Flush lag is WAL written durably on the replica; replay lag is WAL applied and visible to queries there.

1. Transactions committed on the primary but not yet received by the replica are lost. Synchronous replication waits for a replica's acknowledgement, so no committed transaction is lost (at the cost of commit latency and availability if replicas are down).
2. The old primary is cut off (killed, its storage detached or its writes rejected through a lease or token) before the new primary accepts writes, so only one can write.
3. It can lose up to 24 hours of data and restores slowly. Continuous WAL archiving with base backups (pgBackRest, WAL-G) gives point-in-time recovery to within seconds or minutes.
4. It helps when queries filter on the partition key (pruning) and for dropping old data quickly. It slows queries that cannot prune and must touch many partitions, and adds planning overhead.
5. Streaming row changes from the database log to other systems. Uses: keeping a search index or cache in sync, feeding analytics pipelines, and the outbox pattern for events.

## Operating PostgreSQL in Production: Vacuum, Connections, Configuration and Monitoring

**Checkpoint.** Total time (calls × mean) shows where the database actually spends its time.

1. Growing table and index sizes (bloat), slower queries and rising dead tuple counts. Lower `autovacuum_vacuum_scale_factor` for that table, raise `autovacuum_vacuum_cost_limit`, and add autovacuum workers if needed.
2. Transaction IDs are 32-bit; old row versions must be "frozen" before the counter wraps around, or old rows would appear to be in the future. If freezing falls too far behind, PostgreSQL stops accepting new transactions to protect data.
3. Each connection is a process using memory, and many active ones compete for CPU, locks and caches; a pool keeps concurrency near the number the hardware can run efficiently.
4. Replication lag, connection count versus maximum, transaction ID age, disk space and growth, and query latency or long-running transactions (also locks waiting and checkpoint frequency).
5. Logical replication to a new-version cluster, then a short switchover; or `pg_upgrade --link` with a brief outage, after testing on a copy.

## Columnar, Key-Value, Document, Time-Series and Distributed SQL Engines

**Checkpoint.** Column stores read only the needed columns, compress similar values heavily and process them in batches.

1. It reads only the `price` and `year` columns, compressed and scanned in vectors. Fetching one full row needs a read from every column file.
2. All of today's writes go to one partition (hot partition), limiting throughput. Use a high-cardinality key (such as user ID) or add a shard suffix to the date.
3. When data is naturally hierarchical and read as a whole (a product with variants), with a flexible schema. You give up joins and some cross-document constraints and transactions.
4. Consensus (Raft or Paxos) for each range of data and a commit protocol across ranges, with timestamps from synchronised clocks; each write pays cross-region round trips.
5. Timestamps are regular (delta encoding), values change slowly (delta-of-delta and XOR compression), and data is stored by series and time.
