# Replication, Failover, Backups and Partitioning

## Where we are

Chapter 5 covered concurrency on one server. This chapter covers more than one copy and more than one piece: physical streaming replication (shipping the WAL from Chapter 4), logical replication and change data capture, MySQL replication in brief, failover and split brain, backups and point-in-time recovery, and partitioning large tables. It deepens Book 06, Chapter 3 and Book 08, Chapter 7.

Ideas this chapter uses:

- **RPO and RTO**: maximum acceptable data loss and downtime (Book 08, Chapter 7).
- **Synchronous vs asynchronous replication**: whether a commit waits for a replica's acknowledgement (Book 06, Chapter 3).
- **Split brain**: two nodes both acting as primary after a failure (Book 22, Chapter 3 covers consensus).

## The problem

The primary database server's disk fails at 3 a.m. How much data is lost, and how long until the application works again? Read traffic has grown beyond one server. A table has reached 4 TB and maintenance takes all weekend. An engineer runs `DELETE FROM orders` without a `WHERE`. Replication, backups and partitioning answer these, each with precise guarantees and failure modes.

## First principle: replicas copy the primary's change log; how and when they acknowledge it decides how much data you can lose (RPO) and how fast you can recover (RTO)

- **RPO** (recovery point objective): maximum acceptable data loss, measured in time.
- **RTO** (recovery time objective): maximum acceptable downtime.

## Physical (streaming) replication in PostgreSQL

The primary streams WAL records (Chapter 4) to standbys, which replay them continuously — producing byte-identical copies of the whole cluster.

```text
primary ──WAL stream (walsender → walreceiver)──► standby 1 (hot standby: serves read-only queries)
        └───────────────────────────────────────► standby 2
```

```sql
-- on the primary
SELECT client_addr, state, sync_state,
       pg_wal_lsn_diff(pg_current_wal_lsn(), replay_lsn) AS replay_lag_bytes,
       write_lag, flush_lag, replay_lag
FROM pg_stat_replication;
--  client_addr |   state   | sync_state | replay_lag_bytes | write_lag | flush_lag | replay_lag
--  10.0.32.14  | streaming | async      |           163840 | 00:00:00.0012 | 00:00:00.0025 | 00:00:00.0031
```

### Synchronous vs asynchronous

| Mode | Commit waits for | RPO on primary loss | Cost |
|---|---|---|---|
| Asynchronous (default) | Local WAL flush only | Seconds of commits may be lost (whatever was not yet streamed) | Lowest latency |
| `synchronous_commit = remote_write` | Standby received it (OS buffer) | ~0 unless both crash | + network RTT |
| `on` with `synchronous_standby_names` | Standby **flushed** WAL | 0 (unless all sync standbys lost) | + RTT + standby flush |
| `remote_apply` | Standby **applied** it (read-your-writes on the standby) | 0 | Highest |

`synchronous_standby_names = 'ANY 1 (s1, s2)'` waits for any one of two standbys — losing one standby does not block commits. With a single synchronous standby, its failure **blocks all commits** on the primary; always have at least two candidates, or automation that downgrades.

Cross-region synchronous replication adds the inter-region RTT (e.g., 70–150 ms) to every commit; most systems replicate asynchronously across regions and synchronously within a region.

### Replication slots

A **replication slot** makes the primary retain WAL until the consumer confirms it. Without slots, a lagging standby may find the WAL it needs already recycled and must be rebuilt. With slots, **an abandoned slot retains WAL forever and fills the primary's disk** — a classic outage. Set `max_slot_wal_keep_size` and alert on slot lag:

```sql
SELECT slot_name, active, pg_size_pretty(pg_wal_lsn_diff(pg_current_wal_lsn(), restart_lsn)) AS retained
FROM pg_replication_slots;
```

### Reading from replicas

Replicas serve read-only queries, but:

- **Replication lag**: a user who just updated their profile may read stale data from a replica. Strategies: route a user's reads to the primary for a few seconds after their writes, track the LSN of the user's last write and wait until the replica has replayed it (`pg_last_wal_replay_lsn()`), or use `remote_apply` for specific transactions.
- **Query conflicts**: replaying a VACUUM cleanup on the standby can cancel long queries that still need the removed rows (`canceling statement due to conflict with recovery`). `hot_standby_feedback = on` avoids cancellations by telling the primary to keep those rows — at the cost of bloat on the primary. Long analytics queries belong on a separate replica (or a data warehouse).

!!! challenge "Checkpoint: measure replication lag"
    Set up a primary and a streaming replica with Docker, run `pgbench` on the primary, and query `pg_stat_replication` (write, flush and replay lag) on the primary and `pg_last_xact_replay_timestamp()` on the replica. You are ready to continue if you can state the lag in bytes and seconds under load, and explain the difference between flush lag and replay lag.

## Logical replication and CDC

**Logical replication** decodes WAL into row changes (`INSERT/UPDATE/DELETE` per table) and applies them to another database that can have a different version, different indexes or only some tables:

```sql
-- on the source
CREATE PUBLICATION shop_pub FOR TABLE orders, customers;
-- on the target
CREATE SUBSCRIPTION shop_sub CONNECTION 'host=src dbname=shop user=repl' PUBLICATION shop_pub;
```

Uses: **major version upgrades with near-zero downtime** (replicate to a new-version cluster, switch over), consolidating databases, partial replicas, and feeding other systems. Limitations: DDL is not replicated (apply schema changes on both sides), sequences need syncing at cutover, tables need primary keys (or replica identity) for updates and deletes.

**Change data capture** tools (Debezium, AWS DMS, Fivetran, PeerDB) read the same logical stream (PostgreSQL logical decoding, MySQL binlog) and publish changes to Kafka, data warehouses, search indexes and caches — the reliable way to keep derived systems in sync without dual writes (Book 06).

## MySQL replication in brief

MySQL replicates via the **binary log** (row-based format recommended). Replicas apply events with multi-threaded appliers (`replica_parallel_workers`). **GTIDs** (global transaction IDs) make failover and re-pointing replicas reliable. **Semi-synchronous replication** waits for at least one replica to receive the transaction. **Group Replication / InnoDB Cluster** uses a Paxos-based protocol for automatic failover with consistency guarantees.

## Failover

When the primary fails, a standby must be **promoted** and clients redirected. The hard part is doing it safely:

| Problem | Consequence | Mitigation |
|---|---|---|
| False failure detection (network blip) | Two primaries (**split brain**) both accepting writes → divergent data | Consensus-based failure detection (Patroni uses etcd/Consul/Kubernetes leases), fencing the old primary (STONITH, revoking its network or storage access) |
| Promoting a lagging async standby | Losing the commits it had not received | Promote the most advanced standby; synchronous replication for RPO 0 |
| Clients still connected to the old primary | Writes to a node that is no longer primary | Virtual IPs, DNS with low TTL, proxies (PgBouncer/HAProxy) that follow the leader, client libraries with `target_session_attrs=read-write` |
| Old primary rejoining | Its WAL diverged after the failover point | `pg_rewind` to resynchronize it as a standby |

Tools and services: **Patroni** (the standard for self-managed PostgreSQL HA), CloudNativePG and Crunchy PGO (Kubernetes operators), repmgr, pg_auto_failover; managed services (Amazon RDS/Aurora, Cloud SQL, AlloyDB, Azure Database for PostgreSQL) automate failover with typical RTOs of 30 seconds to 2 minutes (Aurora often faster, since storage is shared). Test failover regularly — an untested failover is a hypothesis.

**Aurora, AlloyDB and Neon** separate compute from a distributed, replicated storage layer that consumes the WAL directly; replicas share storage, so adding read replicas does not copy data, and failover does not need WAL catch-up.

## Backups

Replication is **not** a backup: a `DELETE`, a bad migration or ransomware replicates instantly. Backups protect against logical errors and catastrophic loss.

| Method | What | Pros | Cons |
|---|---|---|---|
| **Logical** (`pg_dump`, `mysqldump`, `mydumper`) | SQL or archive of schema + data | Portable across versions; selective restore of tables | Slow for large databases (hours for TBs); restore must rebuild indexes; point-in-time only at the dump moment |
| **Physical base backup** (`pg_basebackup`, pgBackRest, Barman, WAL-G; Percona XtraBackup for MySQL) | Copy of data files + WAL | Fast restore; enables PITR | Same major version; whole cluster |
| **Continuous WAL archiving** | Every WAL segment shipped to object storage | **PITR to any second**; RPO of seconds | Must monitor archiving; storage costs |
| Storage snapshots (EBS, managed service snapshots) | Block-level snapshot | Fast, simple | Need crash-consistency; usually combined with WAL for PITR |

A production-grade PostgreSQL backup setup: **pgBackRest** or **WAL-G** with weekly full + daily differential/incremental backups to S3/GCS in another region/account, continuous WAL archiving, encryption, retention policies, and **automated restore tests** — restoring the latest backup to a scratch instance daily or weekly and running sanity queries. Managed services provide automated backups with PITR (e.g., RDS: up to 35 days); add cross-region/cross-account copies for disaster recovery.

Point-in-time recovery after an accidental delete:

```ini
# postgresql.conf (or recovery settings) on a restored copy — never on production directly
restore_command = 'pgbackrest --stanza=shop archive-get %f "%p"'
recovery_target_time = '2026-12-11 14:31:58+05:30'      # one second before the DELETE
recovery_target_action = 'pause'                         # inspect before promoting
```

Restore to a separate instance, verify the data, then copy the missing rows back to production (or switch over, depending on the damage).

## Partitioning

**Partitioning** splits one logical table into physical child tables by a key.

```sql
CREATE TABLE events (
    id         bigint GENERATED ALWAYS AS IDENTITY,
    created_at timestamptz NOT NULL,
    account_id bigint NOT NULL,
    payload    jsonb,
    PRIMARY KEY (id, created_at)                 -- the partition key must be part of unique keys
) PARTITION BY RANGE (created_at);

CREATE TABLE events_2026_12 PARTITION OF events
    FOR VALUES FROM ('2026-12-01') TO ('2027-01-01');
CREATE INDEX ON events (account_id, created_at);  -- created on every partition
```

Benefits:

- **Partition pruning**: queries with `created_at` conditions scan only matching partitions (visible in EXPLAIN as fewer child scans; also at execution time for parameters).
- **Cheap data retention**: `DROP TABLE events_2025_01` (or `DETACH PARTITION ... CONCURRENTLY`) removes a month instantly, instead of a huge `DELETE` that generates WAL and bloat.
- Smaller per-partition indexes and faster maintenance (VACUUM, REINDEX per partition).
- Different storage per partition (move old partitions to cheaper tablespaces or archive them).

Types: **range** (time — most common), **list** (region, tenant tier), **hash** (spread evenly when there is no natural range). Automate partition creation with `pg_partman` or scheduled jobs; a missing future partition means inserts fail (or land in a default partition).

Costs: queries **without** the partition key touch every partition; unique constraints must include the partition key; thousands of partitions increase planning time and lock overhead — aim for tens to low hundreds of partitions, not tens of thousands.

**Partitioning** (within one database) is different from **sharding** (across many database servers): sharding adds cross-shard queries, distributed transactions and rebalancing (Book 06, Chapter 4; Book 22). Exhaust vertical scaling, read replicas, partitioning and caching before sharding — or adopt a database that shards automatically (Citus, Vitess, CockroachDB, YugabyteDB, Spanner, TiDB — Chapter 8).

## What comes next

You now know how PostgreSQL works internally. Chapter 7 turns that into operational practice: vacuum, transaction ID wraparound, connections and pooling, configuration, monitoring, upgrades and security.

!!! summary "Chapter summary"
    - RPO and RTO define replication and backup requirements.
    - PostgreSQL streaming replication ships WAL to hot standbys; synchronous modes trade latency for zero data loss; use ANY-quorum settings; manage replication slots and lag.
    - Replica reads need lag-aware routing; long standby queries conflict with replay.
    - Logical replication and CDC decode WAL into row changes for upgrades, partial copies and feeding other systems.
    - Safe failover needs consensus-based detection, fencing, client redirection and pg_rewind; Patroni or managed services automate it; test regularly.
    - Replication is not backup: use physical base backups + continuous WAL archiving for PITR, off-site copies and automated restore tests.
    - Range/list/hash partitioning gives pruning, instant retention and smaller maintenance units, at the cost of partition-key constraints and planning overhead; sharding is a different, bigger step.

!!! exercise "Exercises"
    1. Build a primary and two streaming standbys with Docker; measure replication lag under `pgbench` with async and with `ANY 1` synchronous replication, and compare TPS.
    2. Create a replication slot, stop the consumer, generate WAL, and watch disk usage grow; then set `max_slot_wal_keep_size`.
    3. Set up Patroni with etcd for three nodes, kill the primary, and measure failover time and client errors.
    4. Use logical replication to replicate a database from PostgreSQL 16 to 17 and perform a cutover with sequence synchronization.
    5. Convert a 50-million-row events table to monthly range partitions, compare query plans before and after, and implement retention by dropping partitions.

!!! quiz "Quiz"
    1. With asynchronous replication and automatic failover, what data can be lost, and how does synchronous replication change that?
    2. How does a fencing mechanism prevent split brain during failover?
    3. Why is a `pg_dump` taken nightly not enough for an RPO of 5 minutes?
    4. When does partitioning a table help, and when does it make queries slower?
    5. What is change data capture, and give two uses.
