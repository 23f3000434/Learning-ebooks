# Warehouses, Lakes and Lakehouses: Snowflake, BigQuery, Iceberg and Delta

## The problem

A company stores raw data as Parquet files in S3 (a "data lake"), because it is cheap and every tool can read it. Soon, two jobs write to the same table at once and corrupt it. A failed job leaves half-written files that dashboards read. Nobody can delete a user's data for GDPR without rewriting terabytes. Schema changes break readers. Meanwhile another team pays a lot for a cloud warehouse that does all of this correctly but locks the data into one vendor. Open **table formats** bring warehouse guarantees to files in object storage. Understanding both warehouses and lakehouses is how teams choose their data platform.

## First principle: a table is more than files — it needs atomic commits, a consistent snapshot for readers, schema and partition metadata, and efficient row-level changes; warehouses provide these inside a managed service, and table formats provide them as open metadata over files in object storage

## Cloud data warehouses

Modern cloud warehouses **separate storage from compute**. Data lives in cheap, durable object storage in a proprietary columnar format, and stateless compute clusters scale independently, often per team or per workload.

| Warehouse | Architecture notes | Billing model |
|---|---|---|
| **Snowflake** | Micro-partitions (50–500 MB uncompressed, immutable, with min/max metadata); "virtual warehouses" (compute clusters) sized XS–6XL, auto-suspend/resume; time travel, zero-copy cloning | Credits per second of warehouse uptime + storage |
| **BigQuery** | Serverless: Dremel execution tree, Capacitor columnar storage, Colossus storage, shuffle tier in memory | On-demand bytes scanned (≈ $6.25 per TiB in many regions) or reserved slots (capacity editions) |
| **Redshift** | MPP cluster with leader and compute nodes; RA3 nodes with managed storage; Redshift Serverless | Node-hours or RPU-hours |
| **Databricks SQL** | Lakehouse: SQL warehouses over Delta tables, Photon engine | DBUs + cloud compute |
| **ClickHouse** | Open-source columnar database; MergeTree engine with sorted parts; extremely fast for real-time analytics and logs | Self-hosted or ClickHouse Cloud |

### How query cost is controlled

Warehouse costs follow from bytes scanned and compute time. The same habits reduce both:

- **Select only the needed columns.** `SELECT *` on a 300-column table scans every column. In BigQuery, that alone can cost hundreds of dollars per query.
- **Filter on partitioning and clustering columns.** In BigQuery, set `require_partition_filter = true` on large tables so that unfiltered queries are rejected.
- **Materialize** heavy intermediate results, using incremental models (Chapter 5) and materialized views. Recomputing them for every dashboard refresh is expensive.
- Use **auto-suspend** of idle compute (Snowflake: 60 seconds), separate warehouses per workload (ETL vs BI vs data science), resource monitors and budgets.
- Look at the query profile (Snowflake Query Profile, BigQuery execution details). It shows partitions scanned vs total, spills to remote storage, and exploding joins.

```sql
-- BigQuery: partitioned and clustered table
CREATE TABLE analytics.orders
PARTITION BY DATE(created_at)
CLUSTER BY country, status
OPTIONS (require_partition_filter = TRUE)
AS SELECT * FROM staging.orders;

-- dry run shows bytes to be scanned before running (bq query --dry_run)
SELECT country, SUM(amount_cents) FROM analytics.orders
WHERE DATE(created_at) BETWEEN '2026-03-01' AND '2026-03-31'
GROUP BY country;
```

## Data lakes and their problems

A **data lake** is files in object storage, organized by directory conventions and catalogued in a metastore (Hive Metastore, AWS Glue). It is cheap, open, and holds any kind of data. The Hive-style table, "a table is a directory of files", has serious flaws:

- **No atomicity.** A job that writes 500 files and fails after 300 leaves readers seeing a partial table.
- **No isolation.** Concurrent writers overwrite each other. Readers listing a directory during a write see an inconsistent set of files.
- **Listing cost.** Planning a query lists thousands of prefixes in object storage, which is slow and expensive.
- **No row-level changes.** Deleting one user's rows means rewriting whole partitions by hand.
- **Fragile schema evolution.** Renaming a column breaks readers that match columns by name or by position.

## Open table formats: Iceberg, Delta Lake, Hudi

Table formats add a **metadata layer** that tracks exactly which data files make up each version of a table.

### Apache Iceberg

Iceberg was created at Netflix and is now supported by Snowflake, BigQuery, AWS (S3 Tables, Athena, EMR), Databricks, Trino, Spark, Flink and DuckDB.

```text
catalog (REST catalog, Glue, Nessie, Polaris, Unity) → pointer to current metadata file
metadata.json (v12)  : schema(s), partition spec(s), sort order, snapshot list, current snapshot
   └── manifest list (snapshot 8812)  : list of manifests + partition summaries
         └── manifest files            : list of data files + per-file stats (row count, column min/max, null counts)
               └── data files (Parquet) and delete files
```

**Commits are atomic.** A writer creates new data files and metadata, then atomically swaps the catalog's pointer from metadata v12 to v13 with a compare-and-swap. If another writer committed first, the swap fails, and the writer retries after checking for conflicts: **optimistic concurrency** (Book 21, Chapter 5). Readers always use one snapshot, so they see either all of a commit or none of it.

Other capabilities:

- **Time travel**: `SELECT * FROM orders FOR TIMESTAMP AS OF '2026-03-01 00:00:00'`, or by snapshot ID. Useful for reproducing reports and debugging.
- **Schema evolution by column ID**: add, drop, rename or reorder columns safely, because files store field IDs and not only names.
- **Hidden partitioning**: the partition spec is `days(created_at)`, `bucket(16, customer_id)` or `truncate(...)`. Users filter on `created_at` and pruning happens automatically, with no separate `date` column for users to forget. **Partition evolution** changes the spec for new data without rewriting old data.
- **Row-level deletes and updates**: copy-on-write rewrites affected files, which suits read-heavy tables. Merge-on-read writes **delete files** (position deletes, or deletion vectors in format v3) that readers apply, which suits frequent updates. Compaction later merges them in.
- **Maintenance**: `rewrite_data_files` (compaction), `expire_snapshots` (delete old versions and their unreferenced files), `remove_orphan_files`, `rewrite_manifests`.

```sql
-- Spark SQL with Iceberg
CREATE TABLE lake.sales.orders (
  order_id BIGINT, customer_id BIGINT, country STRING, status STRING,
  amount_cents BIGINT, created_at TIMESTAMP)
USING iceberg
PARTITIONED BY (days(created_at), bucket(16, customer_id));

MERGE INTO lake.sales.orders t
USING updates u ON t.order_id = u.order_id
WHEN MATCHED AND u.op = 'delete' THEN DELETE
WHEN MATCHED THEN UPDATE SET *
WHEN NOT MATCHED THEN INSERT *;

-- GDPR erasure: a row-level delete, then expire snapshots so old files containing the data are removed
DELETE FROM lake.sales.orders WHERE customer_id = 4242;
CALL lake.system.expire_snapshots(table => 'sales.orders', older_than => TIMESTAMP '2026-03-08 00:00:00');
CALL lake.system.rewrite_data_files(table => 'sales.orders', where => 'created_at >= TIMESTAMP ''2026-03-01''');
```

Note that time travel conflicts with deletion requirements. Data deleted from the current snapshot remains in old snapshots until they are expired and the files are removed. Set snapshot retention to fit your legal deletion deadlines.

### Delta Lake and Hudi

- **Delta Lake** (Databricks, open source) keeps a transaction log of JSON commit files with periodic Parquet checkpoints in `_delta_log/`. It offers similar features: ACID, time travel, MERGE, deletion vectors, liquid clustering, change data feed. **UniForm** writes Iceberg-compatible metadata so that Iceberg readers can read Delta tables.
- **Apache Hudi** (Uber) is optimized for upserts and incremental pulls ("give me the records changed since commit X"), with copy-on-write and merge-on-read tables.

In 2024–2025 the industry converged on Iceberg as the interoperable standard. Databricks acquired Tabular, the company founded by Iceberg's creators, and Snowflake, AWS and Google all support it.

## The lakehouse

A **lakehouse** combines:

- open formats (Parquet plus a table format) in object storage, as the single copy of data;
- a catalog for governance;
- multiple engines on the same tables: Spark for ETL, Trino or a warehouse for BI, Python and ML tools for data science, Flink for streaming.

Compared with copying data into a warehouse, it avoids lock-in and duplicate copies, and ML workloads can read the same tables. The costs are more components to operate (catalog, compaction, snapshot expiry, access control across engines) and sometimes lower interactive performance than a tuned warehouse.

Many organizations run both. They keep the lake or lakehouse as the system of record for large and raw data, and use a warehouse for curated marts and BI, increasingly by having the warehouse query Iceberg tables directly.

## Catalogs and access control

A catalog maps table names to metadata locations and enforces permissions:

- Hive Metastore (legacy) and AWS Glue;
- Iceberg REST catalog implementations: Apache Polaris, Unity Catalog, Nessie (adds git-like branches for data), Lakekeeper.

Governance features include table, column and row-level permissions, column masking for PII, lineage and auditing (Chapter 6). Because many engines access the same files, enforce permissions in the catalog using **credential vending**: the catalog hands each engine short-lived, scoped storage credentials. Broad bucket access for every engine bypasses governance.

## Real-time analytics stores

Dashboards that need second-level freshness and sub-second queries over event streams use specialized engines:

- **ClickHouse**: MergeTree tables sorted by a primary key, with materialized views that aggregate on insert. Used for observability (Book 07) and product analytics.
- **Apache Pinot**: LinkedIn's "who viewed your profile" and Uber Eats dashboards. Star-tree indexes, upserts, and ingestion directly from Kafka.
- **Apache Druid**: time-series rollups.
- **StarRocks / Apache Doris**: MPP with materialized views, and queries over lake formats.

They ingest from Kafka continuously and pre-aggregate on write, which trades storage and flexibility for query speed.

!!! summary "Chapter summary"
    - Cloud warehouses separate storage and compute; Snowflake (micro-partitions, virtual warehouses), BigQuery (serverless, bytes scanned), Redshift, Databricks SQL and ClickHouse differ in architecture and billing.
    - Control warehouse cost by selecting columns, filtering on partition/cluster keys, materializing, auto-suspending and reading query profiles.
    - Hive-style lakes lack atomicity, isolation, cheap planning, row-level changes and safe schema evolution.
    - Iceberg's catalog → metadata → manifest list → manifests → data-file tree provides atomic optimistic commits, snapshots and time travel, ID-based schema evolution, hidden and evolvable partitioning, row-level deletes and maintenance procedures; Delta and Hudi offer similar features.
    - Lakehouses keep one open copy of data for many engines, governed by catalogs with credential vending; warehouses and lakehouses increasingly coexist over Iceberg.
    - ClickHouse, Pinot, Druid and StarRocks serve real-time analytics with pre-aggregation on ingest.

!!! exercise "Exercises"
    1. Create an Iceberg table locally (Spark or PyIceberg with a SQLite catalog), insert data in three commits, and query each snapshot with time travel.
    2. Run two concurrent writers against the same Iceberg table and observe the optimistic-concurrency conflict and retry.
    3. Delete one customer's rows, then expire snapshots and remove orphan files; verify the old data files are gone.
    4. Compare BigQuery bytes scanned (with `--dry_run`) for `SELECT *`, a column-pruned query, and a query filtered on the partition column.
    5. Load a Kafka topic of events into ClickHouse with a materialized view that keeps per-minute aggregates, and query them.
