# Operating PostgreSQL in Production: Vacuum, Connections, Configuration and Monitoring

## Where we are

Chapters 1–6 explained PostgreSQL's internals. This chapter turns them into daily operations: VACUUM and autovacuum tuning (cleaning up MVCC garbage from Chapter 5), transaction ID wraparound, connections and pooling (each connection is a process, from Book 17, Chapter 2), configuration essentials, a monitoring checklist, upgrades and security.

Ideas this chapter uses:

- **Dead tuples**: old row versions left by updates and deletes (Chapter 5).
- **Connection pooler**: a proxy that shares a few database connections among many clients, such as PgBouncer (Book 05, Chapter 4).
- **Bloat**: wasted space in tables and indexes from dead rows not yet reused.

## The problem

Most PostgreSQL production incidents come from a short list: table bloat because autovacuum could not keep up, a transaction ID wraparound emergency, too many connections exhausting memory, a missing or wrong configuration value, and nobody watching the right metrics. These are operational knowledge, not SQL knowledge, and they are predictable.

## First principle: MVCC creates garbage that VACUUM must remove, connections are processes that cost memory, and every limit needs a metric and an alert

## VACUUM

Every `UPDATE` and `DELETE` leaves dead tuples (Chapter 5). **VACUUM**:

1. Removes dead tuples no snapshot can see and records the free space (FSM).
2. Removes index entries pointing to them.
3. Updates the **visibility map** (enabling index-only scans and letting future vacuums skip pages).
4. **Freezes** old tuples (below).
5. Truncates empty pages at the end of the table.

`VACUUM` runs alongside normal traffic (no exclusive lock). `VACUUM FULL` rewrites the table to return space to the OS but takes an exclusive lock — use `pg_repack` instead on live systems.

### Autovacuum

The autovacuum launcher starts workers for tables whose dead tuples exceed:

```text
threshold = autovacuum_vacuum_threshold + autovacuum_vacuum_scale_factor × reltuples
          = 50 + 0.2 × rows   (defaults)
```

For a 500-million-row table, that is 100 million dead tuples before vacuum starts — far too late. Per-table settings fix this:

```sql
ALTER TABLE orders SET (
  autovacuum_vacuum_scale_factor = 0.01,     -- 1% instead of 20%
  autovacuum_analyze_scale_factor = 0.005,
  autovacuum_vacuum_cost_limit = 2000        -- let it work faster
);
```

Global tuning commonly needed on busy servers: more workers (`autovacuum_max_workers` 5–10), higher `autovacuum_vacuum_cost_limit` (e.g., 2000–10000 on SSDs) or lower `autovacuum_vacuum_cost_delay` (2 ms is the default since PostgreSQL 12), more `maintenance_work_mem` / `autovacuum_work_mem` (so index cleanup happens in one pass). PostgreSQL 17 made vacuum's dead-tuple storage far more memory-efficient.

### What blocks vacuum

VACUUM cannot remove tuples newer than the oldest snapshot still needed (the **xmin horizon**). Common culprits:

```sql
-- oldest transactions and their age
SELECT pid, datname, usename, state, backend_xmin, age(backend_xmin) AS xmin_age,
       now() - xact_start AS xact_duration, left(query, 60)
FROM pg_stat_activity WHERE backend_xmin IS NOT NULL ORDER BY age(backend_xmin) DESC LIMIT 5;

-- replication slots holding xmin (logical slots, or physical with hot_standby_feedback)
SELECT slot_name, xmin, catalog_xmin, active FROM pg_replication_slots;

-- forgotten prepared transactions
SELECT * FROM pg_prepared_xacts;
```

Long analytics queries, idle-in-transaction sessions from application bugs, stale replication slots and forgotten prepared transactions each stop cleanup **for the entire cluster**.

### Measuring bloat

```sql
SELECT relname, n_live_tup, n_dead_tup,
       round(100.0 * n_dead_tup / nullif(n_live_tup + n_dead_tup, 0), 1) AS dead_pct,
       last_autovacuum, autovacuum_count
FROM pg_stat_user_tables ORDER BY n_dead_tup DESC LIMIT 10;
```

`pgstattuple` gives exact figures (expensive on large tables); bloat estimation queries (e.g., from `pgexperts` / `ioguix`) approximate cheaply.

## Transaction ID wraparound

PostgreSQL transaction IDs are 32-bit (about 4.2 billion values), compared with modular arithmetic: each XID sees ~2.1 billion XIDs as "past" and ~2.1 billion as "future". Without intervention, after 2 billion transactions old rows would suddenly appear to be in the future and **vanish**.

**Freezing** prevents this: VACUUM marks old tuples as frozen (visible to everyone, regardless of XID). Autovacuum forces an aggressive anti-wraparound vacuum on any table whose oldest unfrozen XID age exceeds `autovacuum_freeze_max_age` (200 million). If freezing cannot keep up (blocked by long transactions, or disabled autovacuum), PostgreSQL warns at 40 million XIDs remaining and **stops accepting new transactions** at 3 million remaining (older versions: 1 million) to protect data — a hard outage requiring manual VACUUM. Sentry (2015) and Mailchimp's Mandrill (2019) are well-known public examples of wraparound-driven outages.

```sql
SELECT datname, age(datfrozenxid) AS xid_age,
       round(100.0 * age(datfrozenxid) / 2000000000, 1) AS pct_to_wraparound
FROM pg_database ORDER BY 2 DESC;

SELECT c.relname, age(c.relfrozenxid) AS xid_age, pg_size_pretty(pg_total_relation_size(c.oid))
FROM pg_class c WHERE c.relkind = 'r' ORDER BY age(c.relfrozenxid) DESC LIMIT 10;
```

**Alert when xid_age exceeds ~500 million–1 billion**, long before the emergency. High-write databases consume hundreds of millions of XIDs per week (each write transaction uses one; read-only transactions do not). MultiXact IDs (for shared row locks, e.g., from foreign key checks) have their own wraparound and need the same monitoring (`mxid_age(datminmxid)`).

!!! challenge "Checkpoint: find your top queries"
    Enable `pg_stat_statements`, run a mixed workload, and list the top 5 queries by total execution time, with calls, mean time and rows. You are ready to continue if you can choose which query to optimise first and justify it with total time rather than mean time.

## Connections

Each PostgreSQL connection is a **separate OS process** (Book 17) with its own memory: typically 5–15 MB baseline, more with large `work_mem` usage and catalog caches (connections that touched thousands of tables or partitions can use hundreds of MB). Thousands of direct connections cause memory pressure, scheduler contention and slower snapshots (snapshot computation scales with active connections, improved greatly in PostgreSQL 14).

Rules:

- Keep `max_connections` modest (a few hundred); size pools to the **actual parallelism the server can use**: a common starting point is `cores × 2–4` active connections.
- Put a **connection pooler** between applications and the database:

| Pooler | Notes |
|---|---|
| **PgBouncer** | Lightweight, single-threaded (run several), transaction pooling; supports prepared statements in transaction mode since 1.21 |
| PgCat, Odyssey, Supavisor | Multi-threaded, sharding/load-balancing features |
| RDS Proxy, Cloud SQL connectors | Managed |
| Application pools (HikariCP, pgx pool, SQLAlchemy) | Per process; still need a server-side pooler when there are many processes or serverless functions |

**Pooling modes**: *session* (one server connection per client session — no multiplexing benefit for idle clients), *transaction* (server connection returned after each transaction — the useful mode; breaks session state such as `SET`, advisory locks held across transactions, `LISTEN`, temporary tables), *statement* (rare).

The arithmetic that matters: 50 Kubernetes pods × 20-connection pools = 1,000 connections, most idle. With PgBouncer in transaction mode, those 1,000 client connections can share ~50–100 server connections.

## Configuration essentials

Defaults are tuned for tiny machines. Starting values for a dedicated server with 64 GB RAM and 16 cores on SSD (adjust with measurement; tools like PGTune give similar baselines):

| Setting | Starting value | Why |
|---|---|---|
| `shared_buffers` | 16 GB (25% of RAM) | Buffer pool (Chapter 1) |
| `effective_cache_size` | 48 GB | Planner's estimate of total cache (shared buffers + OS) |
| `work_mem` | 16–64 MB | Per sort/hash operation; raise per session for reports |
| `maintenance_work_mem` | 1–2 GB | VACUUM, CREATE INDEX |
| `random_page_cost` | 1.1 | SSD random reads are cheap |
| `effective_io_concurrency` | 200 | Prefetching on SSDs |
| `max_wal_size` | 16–64 GB | Fewer checkpoints |
| `checkpoint_timeout` | 15 min | |
| `wal_compression` | `lz4` or `zstd` | Smaller full-page images |
| `max_connections` | 200–400 (with a pooler) | |
| `huge_pages` | `try` (configure OS huge pages) | Less page-table overhead for large shared buffers (Book 17) |
| `default_statistics_target` | 100 (raise per column for skew) | Planner statistics detail |
| `idle_in_transaction_session_timeout` | 60 s | Kill leaked transactions |
| `log_min_duration_statement` | 250–1000 ms | Log slow queries |
| `log_lock_waits`, `log_temp_files = 0`, `log_autovacuum_min_duration = 0` | on | Visibility into locks, spills and vacuum |

OS-level: disable transparent huge pages for the database (or set to `madvise`), set `vm.swappiness` low, use XFS or ext4 with `noatime`, and avoid overcommitting memory so the OOM killer never targets the postmaster (Book 17).

## Monitoring checklist

| Area | Metric / query | Alert when |
|---|---|---|
| Availability | Can connect and run `SELECT 1`; replication streaming | Any failure |
| Query performance | `pg_stat_statements` latency and calls per query; p95/p99 from the application | Regressions vs baseline |
| Connections | `count(*)` by state from `pg_stat_activity`; pooler wait queues | > 80% of max; clients waiting |
| Long transactions | Max `now() - xact_start`, idle in transaction | > a few minutes |
| Locks | Blocked sessions (`pg_blocking_pids`) | Any sustained blocking |
| Vacuum | Dead tuple ratios, last autovacuum time on hot tables | Hot tables not vacuumed for hours |
| Wraparound | `age(datfrozenxid)`, `mxid_age(datminmxid)` | > 500M–1B |
| Replication | Lag bytes and time; slot retained WAL | Lag > seconds/minutes per SLO; slot retention growing |
| Checkpoints | Requested vs timed checkpoints; buffers written by backends | Frequent requested checkpoints |
| Cache | Buffer hit ratio; disk read IOPS and latency | Hit ratio drop; I/O saturation |
| Disk | Free space for data, WAL and logs | < 20% free; growth projection |
| Errors | Deadlocks, serialization failures, temp file usage, `ERROR`/`FATAL` log rates | Spikes |
| Backups | Last successful backup, WAL archive failures (`pg_stat_archiver`) | Any failure |

Tools: `postgres_exporter` + Prometheus/Grafana, pganalyze, Datadog/New Relic database monitoring, pgwatch, and the cloud providers' Performance Insights / Query Insights.

## Upgrades

- **Minor versions** (17.2 → 17.3): binary-compatible bug and security fixes; restart only. Apply promptly.
- **Major versions** (16 → 17): new on-disk catalog format. Options: `pg_upgrade --link` (minutes of downtime, in place), logical replication to a new cluster (seconds of downtime at switchover, Chapter 6), or dump/restore (hours for large databases). Each major version is supported for 5 years; plan upgrades yearly or every other year. Run `ANALYZE` after `pg_upgrade` (statistics are not carried over before PostgreSQL 18, which preserves them).

## Security essentials

- Authenticate with `scram-sha-256` (not `md5` or `trust`) in `pg_hba.conf`; require TLS (`hostssl`).
- Separate roles: an owner role for migrations, an application role with only DML privileges, read-only roles for analytics; never let applications connect as a superuser.
- Use **row-level security** for multi-tenant isolation where appropriate (`CREATE POLICY tenant_isolation ON orders USING (tenant_id = current_setting('app.tenant_id')::bigint)`), with care for pooling (set the tenant per transaction).
- Audit with `pgaudit`; keep the database off the public internet (private subnets, security groups — Book 19).
- Rotate credentials (IAM authentication on RDS/Cloud SQL, Vault dynamic credentials).

## What comes next

PostgreSQL is a row-oriented, single-primary relational database. The final chapter covers other engines and why they exist: column stores, key-value stores, document stores, time-series databases and distributed SQL.

!!! summary "Chapter summary"
    - VACUUM removes dead tuples, updates the visibility map and freezes old rows; tune autovacuum per table for large, hot tables; find what holds back the xmin horizon.
    - Transaction ID wraparound forces shutdown if freezing falls behind; monitor XID and MultiXact age and alert early.
    - Connections are processes; keep them few and use a pooler (PgBouncer transaction mode) with known session-state limitations.
    - Defaults are tiny: set memory, WAL, checkpoint, planner and logging settings deliberately; tune the OS.
    - Monitor availability, query latency, connections, long transactions, locks, vacuum, wraparound, replication, checkpoints, cache, disk, errors and backups.
    - Plan major upgrades (pg_upgrade or logical replication), and secure authentication, roles, row-level security and network exposure.

!!! exercise "Exercises"
    1. Run an update-heavy `pgbench` workload while an idle-in-transaction session holds a snapshot; watch dead tuples grow and VACUUM fail to remove them; end the session and observe cleanup.
    2. Configure per-table autovacuum settings for a 100-million-row table and compare dead tuple levels over an hour with the defaults.
    3. Put PgBouncer in transaction mode in front of PostgreSQL and run 2,000 client connections with `pgbench -C`; compare server connection count and memory with direct connections.
    4. Build a Grafana dashboard from `postgres_exporter` covering the monitoring checklist above.
    5. Upgrade a test cluster from PostgreSQL 16 to 17 with `pg_upgrade --link`, and record downtime and post-upgrade steps.

!!! quiz "Quiz"
    1. Autovacuum cannot keep up with a table receiving 5,000 updates per second. What symptoms appear and what settings do you change?
    2. What is transaction ID wraparound, and why can it force a database to stop accepting writes?
    3. Why do 2,000 direct connections to PostgreSQL perform worse than 50 pooled connections?
    4. Which five metrics would you alert on for a production PostgreSQL database?
    5. How do you upgrade PostgreSQL across major versions with minimal downtime?
