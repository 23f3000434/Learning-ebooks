# Distributed Batch Processing: MapReduce and Apache Spark

## The problem

A job must join 4 TB of clickstream events with 200 GB of orders every night and compute attribution per marketing channel. One machine reading at 1 GB/s needs over an hour just to read the data once, and the join needs more memory than any single machine has. Distributed batch processing splits data and computation across many machines. Its performance problems — shuffles, skew, spills and small files — follow directly from how data moves between machines.

## First principle: distributed batch engines split data into partitions processed in parallel and move data between machines only when an operation needs records with the same key together (a shuffle); minimizing and balancing shuffles is the core of batch performance

## Before you distribute: single-node engines

Machines have changed. A cloud VM with 64 cores, 512 GB of RAM and NVMe disks can process hundreds of GB with **DuckDB** or **Polars** in seconds to minutes, faster and more cheaply than a cluster that coordinates many small machines. A practical rule: if the working data after filtering and selecting columns fits on one large machine, which today means up to a few TB, try a single-node engine first.

```sql
-- DuckDB directly over Parquet in S3: no cluster, no load step
INSTALL httpfs; LOAD httpfs;
SELECT country, date_trunc('month', created_at) AS month, sum(amount_cents) / 100 AS revenue
FROM read_parquet('s3://acme-lake/orders/date=2026-*/*.parquet', hive_partitioning = true)
WHERE status = 'paid'
GROUP BY ALL
ORDER BY month, revenue DESC;
```

Distributed engines become necessary when data is many TB per job, when jobs need fault tolerance across hours of work, or when many teams share a platform.

## MapReduce: the model

Google's **MapReduce** (2004) and its open-source version, Hadoop, popularized distributed batch processing on commodity machines:

```text
input splits ─► map(record) → (key, value) pairs
                 │ partition by hash(key) → sort → write to local disk
                 ▼ SHUFFLE: each reducer fetches its keys' data from every mapper
               reduce(key, [values]) → output files on HDFS
```

Word count, the canonical example:

```text
map("the cat sat on the mat")  → (the,1) (cat,1) (sat,1) (on,1) (the,1) (mat,1)
shuffle                         → the: [1,1,1,...]   cat: [1,...]
reduce(the, [1,1,1,...])        → (the, 18234)
```

Key ideas that survive in every later system:

- Move computation to the data, so that tasks run on the machines that store their input blocks.
- **Deterministic tasks** can be re-executed on failure. Task-level retries replace distributed transactions.
- **Combiners** pre-aggregate map output locally, which reduces shuffle volume.

Its weaknesses: every job writes intermediate results to disk, multi-step pipelines become chains of jobs, and iterative algorithms such as machine learning and graph algorithms are slow. HDFS still exists in some places. Most new platforms use object storage (S3, GCS, ADLS) instead.

## Apache Spark

**Spark** (2010s, Berkeley AMPLab) generalizes MapReduce:

- It builds a **DAG** of transformations over partitioned datasets.
- It keeps data in memory between stages where possible.
- It optimizes queries through a SQL engine (Catalyst optimizer, Tungsten execution).
- It provides APIs in Scala, Java, Python (PySpark) and SQL, and supports batch, streaming and ML.

### Architecture

```text
driver program (SparkSession)
   │  builds logical plan → optimized physical plan → stages → tasks
   ▼
cluster manager (Kubernetes, YARN, Databricks, EMR)
   ▼
executors (JVM processes on worker nodes), each with N cores and a heap
   └─ run tasks: one task processes one partition
```

### Lazy transformations and actions

```python
from pyspark.sql import SparkSession, functions as F

spark = SparkSession.builder.appName("attribution").getOrCreate()

clicks = spark.read.parquet("s3://acme-lake/clicks/date=2026-03-*/")          # transformation: lazy
orders = spark.read.parquet("s3://acme-lake/orders/date=2026-03-*/")

paid = orders.where(F.col("status") == "paid").select("order_id", "user_id", "amount_cents", "created_at")
last_click = (clicks
    .groupBy("user_id")
    .agg(F.max_by("channel", "ts").alias("last_channel")))                     # wide: needs a shuffle by user_id

result = (paid.join(last_click, "user_id", "left")                              # wide: shuffle (or broadcast)
              .groupBy("last_channel")
              .agg(F.sum("amount_cents").alias("revenue_cents"), F.count("*").alias("orders")))

result.write.mode("overwrite").parquet("s3://acme-lake/marts/attribution/month=2026-03/")   # action: runs the job
```

Transformations build a plan. **Actions** (`write`, `count`, `collect`, `show`) trigger execution.

- **Narrow transformations** (`select`, `where`, `withColumn`) work on each partition independently and are **pipelined** together within a stage.
- **Wide transformations** (`groupBy`, `join`, `distinct`, `orderBy`, `repartition`) need a **shuffle**, which ends one stage and starts another.

`explain()` shows the physical plan:

```text
== Physical Plan ==
AdaptiveSparkPlan
+- HashAggregate(keys=[last_channel], functions=[sum(amount_cents), count(1)])
   +- Exchange hashpartitioning(last_channel, 200)                         ← shuffle
      +- HashAggregate(keys=[last_channel], functions=[partial_sum(...)])   ← map-side partial aggregation
         +- SortMergeJoin [user_id], [user_id], LeftOuter
            :- Sort [user_id]
            :  +- Exchange hashpartitioning(user_id, 200)                  ← shuffle
            :     +- Filter (status = paid)
            :        +- FileScan parquet [order_id,user_id,amount_cents,created_at,status]
            :              PushedFilters: [EqualTo(status,paid)], PartitionFilters: [...]
            +- Sort [user_id]
               +- ObjectHashAggregate(keys=[user_id], functions=[max_by(channel, ts)])
                  +- Exchange hashpartitioning(user_id, 200)               ← shuffle
                     +- ...
```

How to read it:

- `PushedFilters` and `PartitionFilters` show filters applied at the Parquet scan (Chapter 1).
- Each `Exchange` is a shuffle.
- `partial_sum` before the shuffle is the combiner idea from MapReduce.

### The shuffle

In a shuffle, every map task writes its output partitioned by key to local disk, and every reduce task fetches its partition from every map task. For M map tasks and R reduce tasks, that is M × R fetches. The volume crosses the network and disks. Shuffles are typically the most expensive part of a job. To reduce them:

- Filter and project **before** wide operations. The optimizer does much of this automatically, but not across UDFs or cached data.
- Use **broadcast joins** when one side is small, up to roughly hundreds of MB. The small table is sent to every executor and the large table is not shuffled at all. Spark does this automatically below `spark.sql.autoBroadcastJoinThreshold` (10 MB by default). Raise the threshold, or hint `F.broadcast(dim)`, for larger dimension tables.
- Pre-partition or **bucket** tables that are repeatedly joined on the same key. Storage-partitioned joins in Iceberg avoid the shuffle when both sides are bucketed identically.
- Aggregate before joining when possible.

### Partitions and parallelism

- Input partitions follow file splits (`spark.sql.files.maxPartitionBytes`, 128 MB by default).
- Shuffle partitions are set by `spark.sql.shuffle.partitions` (default 200). **Adaptive Query Execution** (AQE, on by default since Spark 3.2) coalesces small shuffle partitions at run time.
- Aim for tasks that process roughly 100–200 MB and run for at least seconds. Thousands of tiny tasks waste scheduling overhead. A few huge tasks waste parallelism and spill to disk.
- Total task slots = executors × cores per executor. A stage with fewer partitions than slots leaves cores idle.

### Data skew

**Skew** happens when a few keys hold a disproportionate share of the data. Examples are a "null" user ID for anonymous clicks, one giant customer, or a default country. One reduce task then gets 40% of the data and runs for an hour while the others finish in minutes. The Spark UI's stage page shows it: max task duration and shuffle read size far above the median.

Fixes:

- **AQE skew join handling** (`spark.sql.adaptive.skewJoin.enabled`, on by default) splits oversized partitions automatically for sort-merge joins.
- Handle hot keys separately, for example by filtering out null keys and processing them on their own.
- **Salting**: add a random suffix (0..N−1) to the hot key on the large side, and replicate the small side N times with each suffix. The hot key is then spread over N tasks.

```python
N = 16
big_salted = big.withColumn("salt", (F.rand() * N).cast("int"))
small_salted = small.crossJoin(spark.range(N).withColumnRenamed("id", "salt"))
joined = big_salted.join(small_salted, ["user_id", "salt"])
```

### Memory, spills and caching

Executor memory is split into execution memory (shuffles, joins, sorts) and storage memory (cached data), which share a unified region, plus overhead memory outside the JVM heap (`spark.executor.memoryOverhead`, needed for PySpark workers, Arrow and native libraries). When execution memory runs out, Spark **spills** to disk. That shows up as "Spill (Memory/Disk)" in the UI and slows tasks considerably. Containers killed for exceeding memory, reported as "Container killed by YARN/Kubernetes for exceeding memory limits", usually need more overhead memory, not more heap.

`df.cache()` keeps a DataFrame in memory for reuse across multiple actions. Cache only data that is reused, and `unpersist()` it afterwards.

### Python and UDFs

PySpark DataFrame operations run inside the JVM engine, so they are fast. Python **UDFs** (`@udf`) ship each row to Python worker processes and serialize it in both directions. They are slow, and the optimizer cannot see inside them. Use built-in functions (`F.when`, `F.regexp_extract`, `F.transform`) whenever possible. Next best are **pandas/Arrow UDFs** (`@pandas_udf`), which process Arrow batches in vectorized form.

### Reading the Spark UI

For a slow job, check in order:

1. **Jobs and stages**: which stage takes the time?
2. **Stage detail**: task duration distribution (skew), shuffle read/write volume, spills, GC time.
3. **SQL tab**: the physical plan with row counts per operator. Look for a join that exploded rows, a missing broadcast, or unexpected full scans.
4. **Executors**: failed tasks, GC time, memory.

## Execution engines beyond Spark

| Engine | Notes |
|---|---|
| **Trino / Presto** | Distributed SQL query engine over lakes and many sources; interactive analytics, MPP pipelined execution (no disk between stages by default) |
| **Spark with native engines** | Photon (Databricks), Apache Gluten + Velox, DataFusion Comet: replace JVM execution with vectorized C++/Rust for 2–5× speed-ups |
| **Apache Flink (batch mode)** | Unified batch/stream engine (Chapter 4) |
| **Dask, Ray** | Python-native distributed computing; Ray dominant for distributed ML and data preprocessing for AI |
| **Polars, DuckDB** | Single-node, vectorized, extremely fast; DuckDB also embedded in many tools |
| **Cloud warehouses** | BigQuery, Snowflake, Redshift — managed distributed SQL (Chapter 3) |

## Fault tolerance and idempotent jobs

Distributed engines recover from task failures by recomputing lost partitions from their lineage (Spark) or from shuffle files. **Jobs** must also be safe to re-run, because orchestrators retry failures and engineers backfill history:

- Write outputs by **overwriting a deterministic partition** (`month=2026-03`), not by appending. A re-run then replaces the output instead of duplicating it.
- Use atomic commits: table formats (Chapter 3), or write to a temporary path and then swap. A failed job must never leave half-written output that downstream jobs read.
- Parameterize jobs by **logical date** (the data interval being processed), not by "now". Re-running March then produces March, even when it runs in June.

!!! summary "Chapter summary"
    - Try single-node engines (DuckDB, Polars) first: one large machine handles hundreds of GB to a few TB.
    - MapReduce established map → shuffle → reduce, data locality, re-executable tasks and combiners.
    - Spark builds lazy DAGs of narrow (pipelined) and wide (shuffling) transformations, optimized by Catalyst and AQE; `explain()` shows pushed filters, exchanges and join strategies.
    - Shuffles dominate cost: filter and project early, broadcast small tables, bucket repeated joins, aggregate before joining.
    - Size tasks to ~100–200 MB; fix skew with AQE, separate hot-key handling or salting; watch spills and memory overhead; prefer built-in functions or pandas UDFs over Python UDFs.
    - Trino, native engines (Photon, Velox, Comet), Ray and warehouses complement Spark; jobs must be idempotent, atomic and parameterized by logical date.

!!! exercise "Exercises"
    1. Query 50 GB of Parquet with DuckDB on one machine and with Spark on a small cluster; compare time and cost.
    2. Run a join with and without a broadcast hint and compare shuffle volumes in the Spark UI.
    3. Create a dataset where one key holds 30% of rows; observe skew in the stage task-duration distribution, then fix it with salting and with AQE.
    4. Replace a Python UDF with built-in functions and with a pandas UDF; measure the difference.
    5. Make a daily job idempotent by overwriting a date partition, then run it twice and prove the output is identical.
