# Transactions, the Write-Ahead Log and Crash Recovery

## Where we are

Chapter 3 covered reading. This chapter covers changing data safely: ACID defined precisely, the write-ahead logging rule (log first, then data pages), commit durability settings, checkpoints, crash recovery (redo, and undo in some engines), and what else the WAL powers (replication, point-in-time recovery, change data capture). It applies the durability ideas of Book 16, Chapter 7 and Book 17, Chapter 5.

Ideas this chapter uses:

- **fsync**: forcing data to stable storage (Book 17, Chapter 5).
- **Sequential vs random writes**: appends are cheap; scattered page writes are expensive (Book 16, Chapter 7).
- **Atomicity**: all of a transaction's changes happen, or none do (Book 05, Chapter 4).

## The problem

The power fails in the middle of a transfer between two accounts. When the database restarts, either both the debit and the credit must be there, or neither. A committed order must never disappear, even if the server crashed one millisecond after replying "OK". And all of this must happen while committing thousands of transactions per second. The write-ahead log is how every serious database achieves this.

## First principle: before changing any data page on disk, write a description of the change to a sequential log and flush it; after a crash, replay the log

## ACID, precisely

| Property | Guarantee | Mechanism |
|---|---|---|
| **Atomicity** | All of a transaction's changes happen, or none | Undo information (old row versions in MVCC, undo logs in InnoDB) + WAL |
| **Consistency** | Constraints (keys, foreign keys, checks) hold after each transaction | Constraint checking; the application's invariants are the application's job |
| **Isolation** | Concurrent transactions behave as specified by the isolation level | Locks, MVCC, serializable checks (Chapter 5) |
| **Durability** | Once commit returns, changes survive crashes | WAL flushed to stable storage before acknowledging commit |

## The write-ahead logging rule

1. Every change to a page produces a **WAL record** describing it (e.g., "insert tuple X into page 812 of relation 24601 at slot 7").
2. Records are appended to the WAL buffer and given a **log sequence number (LSN)** — the byte position in the log.
3. Each data page records the LSN of the last change applied to it (`pd_lsn`).
4. **A dirty data page may be written to disk only after the WAL up to its LSN is flushed** (the "write-ahead" rule).
5. **A transaction is committed when its commit record is flushed** (`fsync`/`fdatasync`) — data pages can be written much later.

Why this is fast: the WAL is written **sequentially**, and one flush can cover many transactions (**group commit**). Data pages are written lazily and in batches by checkpoints and the background writer. A transaction that updates 10 rows on 10 random pages costs one sequential WAL flush at commit, not 10 random page writes.

```text
$ ls /var/lib/postgresql/17/main/pg_wal | head -3
000000010000002A000000C1        ← 16 MB WAL segment files: timeline 1, log 0x2A, segment 0xC1
000000010000002A000000C2
000000010000002A000000C3

SELECT pg_current_wal_lsn();          -- 2A/C2F1B3A8
SELECT pg_walfile_name(pg_current_wal_lsn());
```

`pg_waldump` decodes WAL records:

```text
$ pg_waldump -p pg_wal 000000010000002A000000C2 | head -4
rmgr: Heap        len (rec/tot):  59/  59, tx: 9123401, lsn: 2A/C2000028, desc: INSERT off: 7, flags: 0x00, blkref #0: rel 1663/16384/24601 blk 812
rmgr: Btree       len (rec/tot):  64/  64, tx: 9123401, lsn: 2A/C2000068, desc: INSERT_LEAF off: 112, blkref #0: rel 1663/16384/24610 blk 4410
rmgr: Transaction len (rec/tot):  34/  34, tx: 9123401, lsn: 2A/C20000A8, desc: COMMIT 2026-12-11 10:42:01.123456 UTC
rmgr: Heap        len (rec/tot): 7895/7895, tx: 9123402, lsn: 2A/C20000D0, desc: UPDATE ..., blkref #0: ... FPW
```

The last record includes a **full-page write (FPW)** — the first change to that page since the last checkpoint logs the entire 8 KB page to protect against torn pages (Chapter 1). FPWs are often the majority of WAL volume right after each checkpoint; `wal_compression = lz4` or `zstd` reduces them.

## Commit durability settings

| Setting | Behaviour | Risk |
|---|---|---|
| `synchronous_commit = on` (default) | Commit waits for the local WAL flush | None (with honest storage) |
| `synchronous_commit = off` | Commit returns before the flush; WAL writer flushes within ~3× `wal_writer_delay` (≤ 600 ms) | A crash loses the last fraction of a second of commits, but **never corrupts** the database |
| `synchronous_commit = remote_apply` etc. | Wait for synchronous replicas too (Chapter 6) | Higher latency |
| `fsync = off` | Never flush | **Corruption after OS crash or power loss** — only for throwaway data |

`synchronous_commit = off` can be set per transaction: acceptable for analytics events or session updates, not for payments. MySQL's equivalent knob is `innodb_flush_log_at_trx_commit` (1 = flush each commit; 2 = write to OS each commit, flush each second; 0 = neither) together with `sync_binlog`.

**Storage must honour flushes.** Consumer SSDs and some virtualized or RAID controllers with volatile write caches acknowledge writes before they are durable; databases on them can lose committed data on power loss. Use enterprise SSDs with power-loss protection, battery-backed RAID caches, or cloud volumes (which provide durable writes). `pg_test_fsync` measures how many flushes per second a device actually performs: ~1,000–3,000 on cloud SSD volumes, ~20,000+ on enterprise NVMe with power-loss protection; hundreds of thousands means the device is likely lying.

The 2018 **"fsyncgate"** episode showed another subtlety: on Linux, if `fsync` fails (e.g., I/O error on thin-provisioned or failing storage), the kernel could drop the dirty pages and mark them clean, so a retried `fsync` "succeeded" without the data. PostgreSQL now **panics** on fsync failure and recovers from the WAL instead of retrying.

## Checkpoints

If recovery had to replay the WAL from the beginning of time, restarts would take forever. A **checkpoint**:

1. Records a starting LSN (the redo point).
2. Writes all dirty pages to the data files (spread over time: `checkpoint_completion_target = 0.9`).
3. Writes a checkpoint record and updates `pg_control` to point at it.

After a crash, recovery starts from the last checkpoint's redo point. Old WAL segments before it can be recycled (unless needed by replicas or archiving).

Tuning trade-off:

| More frequent checkpoints | Less frequent checkpoints |
|---|---|
| Faster crash recovery | Slower recovery (more WAL to replay) |
| More full-page writes and more data page writes (the same hot page written repeatedly) | Less I/O overall; fewer FPWs |

PostgreSQL triggers checkpoints by `checkpoint_timeout` (default 5 min) or `max_wal_size` (default 1 GB). Write-heavy systems commonly set `max_wal_size` to tens of GB and `checkpoint_timeout` to 15–30 minutes, and watch for "checkpoints are occurring too frequently" in logs and `pg_stat_checkpointer` (PostgreSQL 17+) / `pg_stat_bgwriter`.

!!! challenge "Checkpoint: measure commit cost"
    Using `pgbench` with a simple insert workload, compare transactions per second with `synchronous_commit = on` and `off`, and with 1 versus 32 clients. You are ready to continue if you can explain why turning it off is much faster, what data could be lost, and why more clients increase throughput (group commit).

## Crash recovery

PostgreSQL's recovery is **redo-only**: replay every WAL record from the redo point forward, applying a change only if the page's LSN is older than the record's LSN (so replay is idempotent). Uncommitted transactions' changes are replayed too, but their row versions remain invisible because their transaction IDs are marked aborted in the commit log (`pg_xact`) — MVCC makes undo unnecessary. Dead versions are later cleaned by VACUUM.

**ARIES** (Algorithms for Recovery and Isolation Exploiting Semantics, IBM 1992), used by InnoDB, SQL Server, DB2 and others, has three phases:

1. **Analysis**: scan from the last checkpoint to find dirty pages and transactions active at the crash.
2. **Redo**: repeat history — reapply all logged changes (committed or not) to bring pages to their state at the crash.
3. **Undo**: roll back uncommitted transactions using undo information, writing **compensation log records** so that a crash during recovery does not undo twice.

InnoDB's **redo log** (`ib_logfile*` / `#innodb_redo`) records physical page changes; its **undo logs** (in undo tablespaces) hold old row versions used both for rollback and for MVCC reads (Chapter 5). Long-running transactions prevent undo purge, making undo grow ("history list length" in `SHOW ENGINE INNODB STATUS`).

## What else the WAL enables

The log of every change is the foundation of much more than crash recovery:

| Use | How |
|---|---|
| **Physical replication** | Stream WAL to standbys that replay it continuously (Chapter 6) |
| **Point-in-time recovery (PITR)** | Base backup + archived WAL → restore to any moment (e.g., one second before `DROP TABLE`) |
| **Logical decoding / change data capture** | Decode WAL into row-level changes: logical replication, Debezium → Kafka, cache invalidation, search indexing, outbox pattern (Book 06) |
| Incremental backups | PostgreSQL 17 `pg_basebackup --incremental` uses WAL summaries to copy only changed blocks |

MySQL's equivalent for replication and CDC is the **binary log** (binlog, row-based format), separate from InnoDB's redo log, kept consistent with it through two-phase commit internally.

## WAL volume as an operational metric

WAL volume drives replication bandwidth, archive storage cost and backup times. Measure it:

```sql
SELECT pg_size_pretty(pg_wal_lsn_diff(pg_current_wal_lsn(), '2A/00000000'));   -- bytes since an earlier LSN
SELECT * FROM pg_stat_wal;     -- records, FPIs, bytes, buffers full (PostgreSQL 14+)
```

Big contributors: full-page writes after checkpoints, non-HOT updates touching many indexes, bulk updates rewriting entire tables (`UPDATE big_table SET flag = false` writes every row twice — old version and new — plus index entries), and index rebuilds. Batch large updates, prefer HOT-friendly schemas, and use `COPY` for bulk loads into fresh tables (with `wal_level = minimal` only where no replication is needed).

## Distributed commit (preview)

When one transaction spans several databases or shards, local WAL is not enough. **Two-phase commit** (prepare on all participants, then commit) provides atomicity at the cost of blocking if the coordinator fails; PostgreSQL exposes it with `PREPARE TRANSACTION` / `COMMIT PREPARED`. Distributed SQL databases replicate the log itself with consensus (Raft/Paxos) so that commit means "a majority durably logged it". Book 22 covers these in depth; microservices usually avoid distributed transactions entirely with sagas and the outbox pattern (Book 06).

## What comes next

WAL makes each transaction atomic and durable. When many transactions run at once, they also need isolation. Chapter 5 covers isolation levels, locks and MVCC.

!!! summary "Chapter summary"
    - ACID: atomicity and durability come from logging; isolation from concurrency control; consistency from constraints plus application logic.
    - WAL rule: log before data; commit = commit record flushed. Sequential logging and group commit make durable transactions fast while data pages are written lazily.
    - Durability depends on honest storage and correct fsync handling; `synchronous_commit = off` risks recent commits but not corruption; `fsync = off` risks corruption.
    - Checkpoints bound recovery time and trade off against write volume and full-page writes.
    - PostgreSQL recovery is redo-only thanks to MVCC; ARIES (analysis, redo, undo with compensation records) is used by InnoDB and others.
    - The WAL also powers replication, point-in-time recovery, CDC and incremental backups; WAL volume is a key operational metric.

!!! exercise "Exercises"
    1. Run `pg_test_fsync` on your laptop and on a cloud VM volume; compare the flush rates.
    2. Use `pg_waldump` to inspect the records produced by a single `INSERT`, an `UPDATE` (HOT and non-HOT), and a `COMMIT`.
    3. Measure WAL bytes generated by updating 1 million rows in one statement vs in batches of 10,000, with and without `wal_compression`.
    4. Benchmark `pgbench` TPS with `synchronous_commit = on` vs `off`; kill the server with `kill -9` during the `off` run and verify the database restarts consistently.
    5. Set up PITR: take a base backup, archive WAL, drop a table, and restore the cluster to one second before the drop using `recovery_target_time`.

!!! quiz "Quiz"
    1. State the WAL rule and why it allows data pages to be written lazily.
    2. What happens during crash recovery in PostgreSQL?
    3. Why do very frequent checkpoints hurt write performance, and why do very rare ones hurt recovery?
    4. What are full-page writes, and what problem do they solve?
    5. What is point-in-time recovery, and what two things does it need?
