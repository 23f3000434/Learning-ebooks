# Columnar, Key-Value, Document, Time-Series and Distributed SQL Engines

## Where we are

Chapters 1–7 covered a row-oriented relational database in depth. This final chapter covers engines optimised for other access patterns: column stores and analytical engines (ClickHouse, DuckDB, Parquet-based warehouses), key-value stores (Redis, DynamoDB), document stores (MongoDB), time-series databases, search engines and distributed SQL (CockroachDB, Spanner). Each uses the structures from Book 20 in different combinations.

Ideas this chapter uses:

- **Access pattern**: which data is read and written together, and how often.
- **Row vs column layout**: storing each row's values together versus each column's values together.
- **Consensus replication**: replicas agreeing on an ordered log (Book 22, Chapter 3 covers Raft).

## The problem

A dashboard query aggregating 2 billion rows takes 9 minutes in PostgreSQL and 0.8 seconds in ClickHouse. A session store needs 500,000 reads per second with sub-millisecond latency. A product catalog has wildly varying attributes. A global application needs strongly consistent writes in three continents. Each requirement is served by a different storage engine design. Knowing the internals lets you choose deliberately and avoid adopting a database for the wrong reasons.

## First principle: every engine optimizes for an access pattern — row stores for fetching whole records by key, column stores for scanning few columns of many rows, hash-based stores for single-key access, and replicated logs for distribution

!!! challenge "Checkpoint: row versus column"
    Generate a 10-million-row CSV of events, load it into PostgreSQL and into DuckDB (or Parquet via DuckDB), and run the same aggregation (`count` and `avg` by day for one event type). You are ready to continue if you can report both times and file sizes, and explain the difference with columnar layout, compression and vectorised execution.

## Column stores and analytical engines

A **row store** keeps all columns of a row together; a **column store** keeps all values of a column together:

```text
row store pages:      [1, 'IN', 'shipped', 499.00, 2026-12-01] [2, 'US', 'pending', 25.00, ...] ...
column store files:   id: [1, 2, 3, ...]   country: ['IN','US','IN', ...]   total: [499.00, 25.00, ...]
```

For `SELECT country, sum(total) FROM orders WHERE created_at >= '2026-01-01' GROUP BY country` over 2 billion rows with 30 columns:

| | Row store | Column store |
|---|---|---|
| Data read | All columns of every row (~300 GB) | 3 columns (~10–20 GB raw), compressed to ~2–4 GB |
| Compression | Moderate (mixed types per page) | High: same-typed, often sorted or repetitive values — dictionary, run-length, delta, frame-of-reference, bit-packing + LZ4/ZSTD (5–20× typical) |
| Execution | Row-at-a-time iterator | **Vectorized**: process batches of 1,000–65,536 values per operator with tight loops and SIMD (Book 16) |
| Skipping | Indexes | Min/max **zone maps** per block (granule), sparse primary index on sort key, partition pruning |

Result: 10–100× faster analytical queries. The trade-off: single-row lookups, updates and deletes are expensive (rewriting or marking parts of immutable column files), so column stores ingest in batches and handle updates through merges or delete vectors.

| Engine | Notes |
|---|---|
| **ClickHouse** | MergeTree tables: data sorted by `ORDER BY` key, written as immutable parts merged in background (LSM-like); sparse index every 8,192 rows; extremely fast scans; materialized views for pre-aggregation |
| **DuckDB** | In-process ("SQLite for analytics"); vectorized; queries Parquet/CSV/JSON directly, including on S3 |
| Snowflake, BigQuery, Redshift, Databricks SQL | Cloud warehouses; storage separated from compute (Book 28) |
| Apache Druid, Pinot | Real-time OLAP with streaming ingestion for user-facing analytics |
| Parquet, ORC (file formats) | Columnar files with row groups, column chunks, page statistics — the storage layer of data lakes (Book 28) |
| PostgreSQL extensions | Citus columnar, Hydra, `pg_duckdb`, `pg_mooncake` add columnar/analytical execution |

**HTAP** systems (TiDB with TiFlash, SingleStore, SQL Server columnstore indexes, Oracle In-Memory, AlloyDB columnar engine) keep a columnar replica of row data for analytics on fresh data.

## Key-value stores

The interface is `get(key)`, `put(key, value)`, `delete(key)`, sometimes range scans.

| Engine | Design | Use |
|---|---|---|
| **Redis / Valkey** | In-memory, single-threaded command execution (I/O threads for networking), rich data structures (strings, hashes, lists, sets, sorted sets as skip lists, streams, HyperLogLog), persistence via RDB snapshots and/or AOF log | Caching, sessions, rate limiters, leaderboards, queues, pub/sub; ~100,000+ ops/s per core with sub-millisecond latency |
| Memcached | In-memory, multi-threaded, slab allocator, LRU per slab class | Simple caching |
| **RocksDB** | Embedded LSM (Chapter 2) | Storage engine inside many databases and stream processors |
| **DynamoDB** | Managed, partitioned by hash of the partition key, B-tree-like sort within a partition, replicated across 3 AZs with Paxos | Predictable single-digit-ms latency at any scale; access-pattern-driven design |
| FoundationDB | Ordered, transactional (serializable) distributed KV; layers build other models on top | Apple (CloudKit), Snowflake's metadata |
| etcd, ZooKeeper, Consul | Small, strongly consistent (Raft/ZAB) stores | Configuration, leader election, Kubernetes state (Book 22) |

Redis persistence nuance: with AOF `appendfsync everysec` (the default when AOF is on), a crash can lose up to ~1 second of writes; RDB snapshots lose everything since the last snapshot. Redis is a primary database only when that loss is acceptable or with careful configuration; replication to replicas is asynchronous by default (`WAIT` gives weak synchronous behaviour).

**DynamoDB design** is driven by access patterns: choose a partition key with high cardinality and even traffic (a hot partition is limited to ~3,000 read units and 1,000 write units per second), use sort keys for one-to-many relationships and range queries, and denormalize; **single-table design** stores several entity types in one table with overloaded keys (`PK = CUSTOMER#42`, `SK = ORDER#2026-12-11#9001`). Global secondary indexes are asynchronously maintained copies. Scans are expensive and slow — every query should be a key lookup or a key-range query.

## Document stores

**MongoDB** stores BSON documents in collections; its WiredTiger engine uses B-trees (with document-level concurrency, MVCC snapshots and compression); secondary indexes on any field including arrays (multikey) and nested fields; replica sets with Raft-like elections; sharding by range or hash of a shard key; multi-document ACID transactions since 4.0 (replica sets) and 4.2 (sharded clusters).

Document modelling rules: embed data accessed together and bounded in size (an order with its line items); reference data that is large, unbounded or shared (a product referenced by many orders); avoid unbounded arrays (documents are limited to 16 MB and large documents are rewritten on update).

Choosing between PostgreSQL `jsonb` and a document database: PostgreSQL handles semi-structured attributes inside a relational model very well (GIN indexes, JSON path queries, constraints on the rest). Document databases fit when the data is naturally hierarchical, schemas vary heavily per record, and horizontal scaling by a shard key is needed from the start.

## Wide-column stores

**Cassandra / ScyllaDB** (and Bigtable/HBase in a different design): tables are partitioned by a **partition key** (consistent hashing over a token ring — Book 20, Chapter 8) and sorted by **clustering columns** within a partition; storage is LSM. Replication across nodes and data centers is configurable per keyspace; consistency is tunable per query (`ONE`, `QUORUM`, `LOCAL_QUORUM`, `ALL`; R + W > N gives read-your-writes). Excellent for very high write throughput and time-ordered data per key (messages per conversation — Discord stored trillions of messages in Cassandra, then ScyllaDB). Requirements: design one table per query, keep partitions bounded (e.g., bucket by day: `PRIMARY KEY ((channel_id, day), message_id)`), avoid tombstone-heavy patterns.

## Time-series databases

Time-series data (metrics, IoT readings, prices) is append-mostly, queried by time range and aggregated, with retention policies.

| Engine | Design |
|---|---|
| **TimescaleDB** (PostgreSQL extension) | Automatic time partitioning (hypertables, chunks), columnar compression of old chunks (90%+ savings), continuous aggregates, full SQL |
| **Prometheus TSDB** | In-memory head block + 2-hour immutable blocks; Gorilla-style compression (delta-of-delta timestamps, XOR-encoded floats: ~1.3 bytes per sample) |
| InfluxDB 3 | Built on Apache Arrow, DataFusion and Parquet |
| VictoriaMetrics, Mimir, Thanos | Scalable Prometheus-compatible storage |
| ClickHouse | Often used for logs, traces and metrics at scale |

**Cardinality** (number of distinct series = combinations of label values) is the main cost driver: a label with user IDs creates millions of series and exhausts memory. Keep labels low-cardinality (Book 07).

## Search engines

Elasticsearch/OpenSearch (Lucene) and newer engines (Meilisearch, Typesense, Vespa, Tantivy-based Quickwit) maintain inverted indexes (Chapter 2) with relevance ranking, faceting, aggregations, and vector search. They are **secondary** stores: keep the source of truth in a database and feed the index via CDC or an outbox; expect eventual consistency (near-real-time refresh, ~1 second in Elasticsearch).

## Graph databases

Neo4j stores nodes and relationships with direct pointers (**index-free adjacency**), making multi-hop traversals fast regardless of total graph size. Queries in Cypher or GQL (ISO standard, 2024). Good for highly connected queries of variable depth (fraud rings, recommendations, network topology, permissions). Many "graph" needs are served adequately by relational recursive queries or specialized services (Book 20, Chapter 5).

## Distributed SQL (NewSQL)

These systems offer SQL and ACID transactions with automatic sharding and replication:

| System | Design |
|---|---|
| **Google Spanner** | Data split into ranges replicated with Paxos; **TrueTime** (GPS + atomic clocks with bounded uncertainty) provides externally consistent timestamps; commit waits out the uncertainty (~few ms) |
| **CockroachDB** | Ranges (~512 MB) replicated with Raft; MVCC on Pebble (LSM); hybrid logical clocks; Serializable by default; PostgreSQL wire protocol |
| **YugabyteDB** | Raft-replicated tablets on DocDB (RocksDB-based); reuses PostgreSQL's query layer |
| **TiDB** | Stateless SQL layer (MySQL-compatible) + TiKV (Raft + RocksDB) + TiFlash columnar replicas |
| **Vitess** | Sharding middleware for MySQL (YouTube, Slack, GitHub, Shopify-scale deployments) |
| **Citus** | PostgreSQL extension that distributes tables by a distribution column across worker nodes |
| Aurora DSQL, Spanner-like managed offerings | Serverless distributed SQL |

Costs to understand (Book 22 explains the theory):

- Every write is a consensus round trip among replicas (a few ms within a region; tens to hundreds of ms when replicas span continents).
- Cross-shard transactions need distributed commit protocols; contention on hot rows causes retries.
- Schema and key design still matter: sequential primary keys create hot ranges at the "end" of the keyspace (use hash-sharded indexes or UUIDs), and locality settings (regional tables, follower reads) control latency.

## Embedded databases

**SQLite** is the most widely deployed database (every phone, browser and many desktop apps). Single file, B-tree storage, WAL mode for concurrent readers with one writer, full SQL, extremely well tested. Increasingly used server-side for read-heavy sites and per-tenant databases (Litestream for continuous replication to S3, LiteFS, Turso/libSQL, Cloudflare D1). Limits: one writer at a time per database file, and replication/HA must be added externally.

## How to choose

| Requirement | Strong default |
|---|---|
| General OLTP with relations, constraints and transactions | **PostgreSQL** (or MySQL) |
| Analytics over large data | Column store: ClickHouse, DuckDB, a cloud warehouse |
| Caching, ephemeral fast state, rate limiting | Redis/Valkey |
| Massive write throughput, known key-based access, multi-DC | Cassandra/ScyllaDB, DynamoDB |
| Serverless key-value with predictable latency at any scale | DynamoDB (or Firestore, Cosmos DB) |
| Flexible documents with horizontal scaling | MongoDB (or PostgreSQL jsonb if relational needs dominate) |
| Metrics and time series | Prometheus-compatible TSDB; TimescaleDB for SQL |
| Full-text and relevance | Elasticsearch/OpenSearch or PostgreSQL FTS for modest needs |
| Global strongly consistent SQL | Spanner, CockroachDB, YugabyteDB |
| Embedded/local | SQLite, DuckDB, RocksDB |

Start with PostgreSQL unless a requirement clearly exceeds it; add specialized stores as **derived** systems fed by CDC before replacing the system of record. Every additional database adds operational load: backups, monitoring, upgrades, security, and expertise.

## What comes next

Book 21 is complete: you know how databases store, index, query, protect and replicate data. Book 22 moves from one database server to many machines: distributed systems, covering failures and time, replication and consistency models, consensus, distributed transactions, partitioning, logs and streams, CRDTs and how to test such systems.

!!! summary "Chapter summary"
    - Column stores read only needed columns, compress 5–20×, skip blocks with zone maps and execute vectorized — 10–100× faster analytics, slower point updates.
    - Key-value stores (Redis, RocksDB, DynamoDB, etcd) range from in-memory caches to managed partitioned databases; DynamoDB design starts from access patterns and partition keys.
    - Document stores (MongoDB/WiredTiger) fit hierarchical, variable data; embed bounded data, reference unbounded data.
    - Wide-column stores (Cassandra/ScyllaDB) excel at write-heavy, partition-keyed, time-ordered data with tunable consistency.
    - Time-series engines compress samples heavily; cardinality is the cost driver. Search and graph databases serve specialized queries, usually as derived stores.
    - Distributed SQL (Spanner, CockroachDB, YugabyteDB, TiDB, Vitess, Citus) adds automatic sharding and consensus replication at the cost of write latency and key-design care.
    - Default to PostgreSQL; add specialized engines deliberately, fed by CDC.

!!! summary "Book 21 summary"
    You can now explain how databases store rows in pages and cache them, how B+ tree, LSM, GIN, GiST, BRIN and vector indexes work and what they cost, how queries are planned and how to read EXPLAIN ANALYZE, how the WAL provides atomicity, durability and recovery, how isolation levels, locks and MVCC behave and how to fix lost updates and write skew, how replication, failover, PITR backups and partitioning work, how to operate PostgreSQL (vacuum, wraparound, pooling, configuration, monitoring, upgrades), and when to choose columnar, key-value, document, wide-column, time-series, search, graph or distributed SQL engines. Next: **Book 22 — Distributed Systems in Depth**.

!!! exercise "Exercises"
    1. Load the same 100-million-row dataset into PostgreSQL and ClickHouse (or DuckDB); compare storage size and the time of three aggregate queries.
    2. Design a DynamoDB single-table schema for customers, orders and order items supporting five listed access patterns; verify each is a key or key-range query.
    3. Model chat messages in Cassandra with bounded partitions and write the queries for "latest 50 messages in a channel" and "messages before a cursor".
    4. Measure Redis throughput with `redis-benchmark` with and without AOF `appendfsync always`.
    5. Deploy a 3-node CockroachDB cluster locally, kill one node during a write workload, and observe availability and latency.

!!! quiz "Quiz"
    1. Why is a column store fast for `SELECT avg(price) FROM sales WHERE year = 2025` but slow for fetching one full order by ID?
    2. A DynamoDB table uses `date` as its partition key. What problem does this cause?
    3. When is a document store a better fit than a relational database, and what do you give up?
    4. How does a distributed SQL database keep a transaction across regions consistent, and what does it cost?
    5. Why do time-series databases compress so well?
