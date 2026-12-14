# Analytical Data: OLAP, Columnar Storage, Parquet and Data Modelling

## The problem

The product database answers "show order 81234" in a millisecond. The finance team asks "revenue by country and month for the last two years, excluding refunds". On a production PostgreSQL with 2 billion order rows, that query runs for 40 minutes, saturates the disks and slows down checkout for customers. Analytical workloads differ so much from transactional ones that they need different storage formats, engines and data models. That difference is the basis of the entire data-engineering field.

## First principle: analytical queries read a few columns of very many rows and aggregate them, so analytical systems store data by column, compress it heavily, skip irrelevant data using metadata, and process it in vectorized batches across many cores and machines

## OLTP versus OLAP

| | OLTP (transactional) | OLAP (analytical) |
|---|---|---|
| Typical query | Read/write one or a few rows by key | Scan and aggregate millions to billions of rows |
| Columns touched | Most columns of a few rows | Few columns of many rows |
| Latency target | Milliseconds | Seconds to minutes |
| Concurrency | Thousands of small transactions | Tens of large queries |
| Data freshness | Current | Minutes to a day old (often fine) |
| Storage layout | Row-oriented pages, B-tree indexes (Book 21) | Column-oriented files, partitions, zone maps |
| Systems | PostgreSQL, MySQL, Oracle, DynamoDB | BigQuery, Snowflake, Redshift, Databricks, ClickHouse, DuckDB, Trino, Spark |

Running analytics on the production OLTP database is fine at small scale. At larger scale, copy the data into an analytical system through batch extracts, change data capture or streams (Chapter 5). A read replica postpones the problem, because analytical scans still compete for its I/O and cache.

**HTAP** systems try to serve both workloads, for example TiDB with TiFlash, SingleStore, AlloyDB's columnar engine, and PostgreSQL extensions such as pg_duckdb and Hydra. They are useful in some cases, but most organizations still separate the two.

## Column-oriented storage

A row store keeps each row's values together. A **column store** keeps each column's values together:

```text
row store (one page):     [1, 'IN', paid, 1999, 2026-03-01] [2, 'US', paid, 4500, 2026-03-01] ...
column store:             order_id:     1, 2, 3, 4, ...
                          country:      IN, US, IN, IN, ...
                          status:       paid, paid, refunded, paid, ...
                          amount_cents: 1999, 4500, 1250, 899, ...
```

Why it wins for analytics:

1. **Read only the needed columns.** `SUM(amount_cents) GROUP BY country` reads 2 of 6 columns.
2. **Compression is far better.** Values in one column share a type and often repeat (country codes, statuses, sorted timestamps), so specialized encodings shrink them dramatically.
3. **Vectorized execution.** Operating on arrays of one type at a time uses SIMD and keeps CPU caches full (Book 16, Chapter 6). This is how DuckDB, ClickHouse and Velox process billions of values per second per machine.

The costs: writing a single row touches every column file, and point lookups and updates are slow. Column stores therefore load data in large batches and handle updates with delete markers or by rewriting files.

### Encodings

| Encoding | Idea | Good for |
|---|---|---|
| **Dictionary** | Store distinct values once; replace values with small integer codes | Low-cardinality strings (country, status, category) |
| **Run-length (RLE)** | Store (value, count) for repeated runs | Sorted or clustered columns |
| **Bit packing** | Use only as many bits as the maximum code needs | Dictionary codes, small integers |
| **Delta** | Store differences between consecutive values | Timestamps, sorted IDs |
| **Frame of reference** | Store values relative to a block minimum | Integers in a narrow range |

General-purpose compression (Snappy, LZ4, ZSTD) is applied after encoding. ZSTD typically compresses better than Snappy at similar decompression speed.

## Parquet in detail

**Apache Parquet** is the standard open columnar file format, read and written by Spark, Trino, DuckDB, BigQuery, Snowflake, pandas, Polars and pretty much every other data tool.

```text
file
 ├── row group 1 (e.g. ~1M rows / 128 MB)
 │     ├── column chunk: order_id      → pages (each ~1 MB): encoded + compressed values
 │     ├── column chunk: country       → dictionary page + data pages
 │     └── ...
 ├── row group 2 ...
 └── footer: schema, row group locations, per-column-chunk statistics (min, max, null count), encodings
```

A measurement on 10 million synthetic order rows with six columns (order ID, customer ID, country, status, amount, timestamp), made with PyArrow 22 on a laptop for this book:

| Format | Size | Time: read `country`, `amount_cents` and sum by country |
|---|---|---|
| CSV | 539.0 MB | 1.80 s (pandas, parsing only the two columns) |
| Parquet + Snappy | 221.8 MB | — |
| Parquet + ZSTD | 152.6 MB | 0.22 s (PyArrow) |

The ZSTD Parquet file is 3.5× smaller than the CSV, and the query is 8× faster. The file had 10 row groups of 1,048,576 rows. The `country` column chunk in a row group, with 8 distinct values, used dictionary and RLE encodings and took **395 KB for a million values**, about 3 bits per value. The footer's statistics for that chunk recorded min `BR` and max `US`.

### Skipping data

Engines avoid reading data at three levels:

1. **Partition pruning**: data laid out as `orders/date=2026-03-01/part-000.parquet` lets `WHERE date = '2026-03-01'` read one directory.
2. **Row-group skipping** with footer statistics: if a row group's `amount_cents` max is 500 and the query asks for `amount_cents > 10000`, the row group is skipped. This works only if the data is **clustered** by the filter column. Sorted or clustered data makes min/max ranges narrow, while randomly ordered data makes every range cover everything.
3. **Page indexes and Bloom filters** (optional in Parquet) skip pages, or answer equality tests on high-cardinality columns such as `customer_id = 123`.

So **sort order and partitioning are the most important physical design decisions** in analytical storage. Partition by a column almost every query filters on, typically date, with partitions of hundreds of MB to a few GB. Within partitions, sort or cluster by the next most common filter. Systems automate this as clustering keys (Snowflake), clustered tables (BigQuery), Z-ordering and liquid clustering (Delta), and sort orders (Iceberg).

### The small-files problem

Streaming jobs and frequent small loads produce thousands of tiny files of a few KB to a few MB. Each file costs metadata operations, an object-store request (S3 GET latency is around 10–100 ms) and footer parsing, so queries become slow. Fix it with **compaction**: periodic jobs that rewrite small files into files of ~128 MB–1 GB. Table formats include compaction procedures for this (Chapter 3).

### Other formats

| Format | Use |
|---|---|
| **ORC** | Columnar, similar to Parquet; common in the Hive ecosystem |
| **Avro** | Row-oriented with an embedded schema; good for streaming records and Kafka messages, schema evolution |
| **Arrow** | **In-memory** columnar format; zero-copy exchange between processes and languages (pandas ↔ Spark ↔ DuckDB), Arrow Flight for network transfer |
| **JSON / CSV** | Interchange and raw landing; slow and ambiguous (types, quoting, encodings) — convert to Parquet early |
| **Lance, Vortex, Nimble** | Newer columnar formats optimized for ML/random access and modern hardware |

## Dimensional modelling

Analytical schemas are designed for understandable, fast queries, not for normalization. Ralph Kimball's **dimensional model** (star schema) has two parts:

- **Fact tables**: measurements of business events, at a declared **grain** (one row per order line, per page view, per payment). They hold numeric measures and foreign keys to dimensions, and they are very large.
- **Dimension tables**: the context used to filter and group (customer, product, date, store). They are wide and descriptive, and relatively small.

```text
                dim_date
                   │
dim_customer ── fact_order_line ── dim_product
                   │
                dim_store

fact_order_line(date_key, customer_key, product_key, store_key, order_id, quantity, net_amount, discount_amount, tax_amount)
dim_product(product_key, sku, name, brand, category, subcategory, launched_on, is_active)
dim_date(date_key, date, day_of_week, week, month, quarter, year, is_holiday, fiscal_period)
```

```sql
SELECT d.year, d.month, p.category, SUM(f.net_amount) AS revenue
FROM fact_order_line f
JOIN dim_date d    ON f.date_key = d.date_key
JOIN dim_product p ON f.product_key = p.product_key
WHERE d.year = 2026
GROUP BY 1, 2, 3;
```

Design rules:

- **Declare the grain first.** Mixing grains in one fact table, such as order-level shipping fees on line-level rows, causes double counting.
- **Additive measures** (amounts, quantities) can be summed across any dimension. **Semi-additive** ones (account balances) cannot be summed over time. **Non-additive** ones (ratios, percentages) must be computed from additive components (sum of numerators / sum of denominators), never averaged.
- **Conformed dimensions** are shared by several fact tables, for example one `dim_customer` used by orders, support tickets and marketing. That lets metrics be compared across business processes.

### Slowly changing dimensions

A customer moves from Pune to Bengaluru. Should last year's orders count toward Pune or Bengaluru?

| Type | Handling | Result |
|---|---|---|
| SCD 1 | Overwrite the attribute | History reflects the current value; simple |
| **SCD 2** | Add a new row with a new surrogate key and validity dates; facts point to the version valid at the time | Accurate history; most common for important attributes |
| SCD 3 | Keep a "previous value" column | Limited history |

```text
dim_customer
customer_key | customer_id | city      | valid_from | valid_to   | is_current
1001         | C-42        | Pune      | 2023-05-01 | 2026-02-14 | false
1874         | C-42        | Bengaluru | 2026-02-15 | 9999-12-31 | true
```

Tools generate SCD 2 automatically, for example dbt snapshots (Chapter 5).

### Other modelling approaches

- **One big table (OBT)**: a fully denormalized wide table, cheap to query in columnar engines because unused columns cost nothing. Popular for dashboards. It duplicates dimension data and is hard to keep consistent.
- **Data Vault**: hubs, links and satellites, designed for auditable integration of many changing sources. It is used in large enterprises, with marts built on top.
- **Medallion layers** (bronze → silver → gold): raw ingested data, then cleaned and conformed data, then business-level aggregates and marts. This is a pipeline organization, not a modelling technique. It combines with star schemas in the gold layer.
- **Semantic layer / metrics layer**: metric definitions such as "net revenue" and "active user" defined once in code, using the dbt Semantic Layer, Cube or LookML, so every dashboard computes them the same way. Inconsistent metric definitions are among the most common and most costly data problems in organizations.

!!! summary "Chapter summary"
    - OLTP serves many small keyed transactions; OLAP scans and aggregates few columns of many rows; separate them as scale grows.
    - Column stores read only needed columns, compress with dictionary, RLE, bit-packing and delta encodings plus ZSTD/Snappy, and execute vectorized.
    - Parquet organizes row groups, column chunks and pages with footer statistics; measured: 539 MB CSV → 153 MB ZSTD Parquet and an 8× faster aggregation.
    - Partition pruning, row-group statistics and Bloom filters skip data — so partitioning and sort order are the key physical decisions; compact small files.
    - Avro for row-oriented streaming records, Arrow for in-memory exchange, CSV/JSON only for landing.
    - Dimensional models: facts at a declared grain, conformed dimensions, additive measures, SCD type 2 for history; OBT, Data Vault, medallion layers and semantic layers serve related needs.

!!! exercise "Exercises"
    1. Generate 10 million rows, write CSV and Parquet with Snappy and ZSTD, and reproduce the size and query-time comparison on your machine.
    2. Write the same Parquet data sorted by date and unsorted; query one week with DuckDB and compare bytes read using `EXPLAIN ANALYZE`.
    3. Inspect a Parquet file's metadata with `parquet-tools` or PyArrow: row groups, encodings and statistics per column.
    4. Design a star schema for a food-delivery business (orders, deliveries, restaurants, riders) with declared grains and conformed dimensions.
    5. Implement SCD type 2 for a customer dimension in SQL with `MERGE` and test it with three successive changes.
