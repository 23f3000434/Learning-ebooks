# Isolation Levels, Locking and MVCC

## Where we are

Chapter 4 made transactions atomic and durable. This chapter covers isolation: the anomalies concurrent transactions can cause (dirty reads, non-repeatable reads, phantoms, lost updates, write skew), the standard isolation levels and what real databases provide, locks, MVCC (keeping multiple row versions so readers do not block writers), and serializable snapshot isolation. It builds on Book 05, Chapter 4 and the synchronisation ideas of Book 17, Chapter 3.

Ideas this chapter uses:

- **Transaction ID**: a number identifying each transaction, used to decide which row versions it can see.
- **Snapshot**: the set of transactions whose effects a statement or transaction can see.
- **Lock**: a mechanism preventing conflicting access (Book 17, Chapter 3).

## The problem

Two customers buy the last ticket at the same moment, and both succeed. A balance check passes in two concurrent withdrawals, and the account goes negative. A report reads half of a batch update. A migration adding a column blocks the whole application for two minutes. A deadlock error appears in logs every few minutes. These are concurrency control problems, and the fixes depend on exactly what your database's isolation level guarantees — which is often less than people assume.

## First principle: isolation levels define which anomalies concurrent transactions may observe; databases implement them with locks, multiple row versions, or both

## The anomalies

| Anomaly | What happens | Example |
|---|---|---|
| **Dirty read** | Read another transaction's uncommitted change | See a balance that is later rolled back |
| **Non-repeatable read** | Read the same row twice and get different values | Price changes between two reads in one transaction |
| **Phantom read** | Re-run a range query and get new rows | `COUNT(*) WHERE room = 5 AND day = ...` changes |
| **Lost update** | Two read-modify-write cycles overwrite each other | Both read stock = 1, both write stock = 0, two items sold |
| **Write skew** | Two transactions read overlapping data, write different rows, and together violate an invariant | Two doctors each check "another doctor is on call", both go off call; nobody is on call |
| Read skew | See parts of two different committed states | Transfer: read account A before, account B after |

## The standard levels and what databases actually do

| Level (SQL standard) | Forbids | PostgreSQL | MySQL InnoDB |
|---|---|---|---|
| Read uncommitted | — | Behaves as Read committed | Allows dirty reads |
| **Read committed** | Dirty reads | **Default**. Each statement sees a fresh snapshot | Each consistent read sees a fresh snapshot |
| **Repeatable read** | + non-repeatable reads | **Snapshot isolation**: one snapshot per transaction; also prevents phantoms; concurrent update of the same row → serialization error | **Default**. Snapshot for plain reads, but locking reads and writes see the latest data; gap locks prevent some phantoms |
| **Serializable** | All anomalies (equivalent to some serial order) | **SSI** (serializable snapshot isolation): detects dangerous patterns and aborts one transaction | Converts plain SELECTs to locking reads (`LOCK IN SHARE MODE`) |

Oracle's "serializable" is snapshot isolation, which permits write skew. Know your database's real semantics, not the standard's names.

## Locks

Even MVCC databases use locks for writes and DDL.

**Row-level locks** (PostgreSQL):

| Statement | Lock taken on rows |
|---|---|
| `UPDATE`, `DELETE` | `FOR UPDATE` (exclusive for writers) |
| `SELECT ... FOR UPDATE` | Exclusive: blocks other writers and other FOR UPDATE |
| `SELECT ... FOR NO KEY UPDATE` | Weaker; taken by updates not changing keys |
| `SELECT ... FOR SHARE` | Shared: blocks writers |
| `SELECT ... FOR KEY SHARE` | Taken by foreign key checks |
| Plain `SELECT` | **No row locks** — readers never block writers and vice versa |

Modifiers: `NOWAIT` (error instead of waiting), `SKIP LOCKED` (skip locked rows — the basis of reliable job queues in PostgreSQL):

```sql
-- a worker claims one job; concurrent workers skip rows others have locked
BEGIN;
SELECT id, payload FROM jobs
WHERE status = 'queued' AND run_at <= now()
ORDER BY run_at
FOR UPDATE SKIP LOCKED
LIMIT 1;
-- ... process ...
UPDATE jobs SET status = 'done' WHERE id = $1;
COMMIT;
```

Libraries such as **River** (Go), **Oban** (Elixir), **Graphile Worker** (Node.js), **Solid Queue** (Rails) and `pgmq` build on this pattern.

**Table-level locks** matter for DDL. `ALTER TABLE` usually takes an `ACCESS EXCLUSIVE` lock, which conflicts with everything, including `SELECT`. The dangerous sequence:

```text
T1: long-running SELECT on orders (holds ACCESS SHARE)
T2: ALTER TABLE orders ADD COLUMN note text;   → waits for T1 (needs ACCESS EXCLUSIVE)
T3..T1000: ordinary SELECTs and INSERTs on orders → queue behind T2's pending lock request
→ the application stalls even though ALTER itself would take milliseconds
```

Safe migrations: `SET lock_timeout = '2s'` before DDL and retry on failure; avoid table rewrites (adding a column with a constant default is instant since PostgreSQL 11; changing a column type rewrites the table); add constraints `NOT VALID` then `VALIDATE CONSTRAINT` separately; create indexes `CONCURRENTLY`; backfill in batches. Tools: `pgroll`, `squawk` (lints migrations), `strong_migrations` (Rails), gh-ost/pt-osc (MySQL).

### InnoDB gap and next-key locks

InnoDB locks **index records and the gaps between them** in Repeatable Read for locking reads and writes, to prevent phantoms:

```sql
-- index on (room_id, day); T1:
SELECT * FROM bookings WHERE room_id = 5 AND day BETWEEN '2026-12-20' AND '2026-12-22' FOR UPDATE;
-- locks matching records and the gaps around them; T2 cannot INSERT a booking for room 5 on 2026-12-21
```

Gap locks are a frequent source of unexpected blocking and deadlocks in MySQL under high concurrency inserts; Read Committed disables most gap locking (and is a common choice for high-write MySQL workloads, with application-level care for phantoms).

### Deadlocks

```text
T1: UPDATE accounts SET ... WHERE id = 1;   -- locks row 1
T2: UPDATE accounts SET ... WHERE id = 2;   -- locks row 2
T1: UPDATE accounts SET ... WHERE id = 2;   -- waits for T2
T2: UPDATE accounts SET ... WHERE id = 1;   -- waits for T1 → cycle
```

The database detects the cycle (PostgreSQL checks after `deadlock_timeout` = 1 s) and aborts one transaction with `ERROR: deadlock detected`. Prevention: **acquire locks in a consistent order** (e.g., sort IDs before updating several rows), keep transactions short, and retry deadlock victims (they are safe to retry). Diagnose with the log message (it lists the statements) and `pg_locks` / `SHOW ENGINE INNODB STATUS` ("LATEST DETECTED DEADLOCK").

!!! challenge "Checkpoint: reproduce write skew"
    In two `psql` sessions at `REPEATABLE READ`, reproduce the on-call doctors example: both check that at least two doctors are on call, then each takes a different doctor off call, and both commit. Then repeat at `SERIALIZABLE`. You are ready to continue if the first run leaves zero doctors on call, and the second aborts one transaction with a serialisation error.

## MVCC: multi-version concurrency control

Instead of making readers wait for writers, the database keeps **multiple versions** of each row. Each transaction reads the versions visible in its **snapshot**.

### PostgreSQL's implementation

Every tuple has `xmin` (creating transaction) and `xmax` (deleting/replacing transaction, 0 if none). An `UPDATE` does not modify a row in place: it marks the old version's `xmax` and inserts a new version with a new `xmin` (Chapter 1).

A **snapshot** records: `xmin` (all transactions below this are finished), `xmax` (all transactions at or above haven't started from the snapshot's view), and the list of in-progress transaction IDs.

```sql
SELECT pg_current_snapshot();   --  9123390:9123405:9123391,9123398
```

A tuple version is visible if its creator committed before the snapshot and its deleter (if any) had not committed before the snapshot. Commit status is looked up in `pg_xact` (2 bits per transaction) and cached in tuple **hint bits** — which is why the first read after a bulk load can cause writes (setting hint bits).

Consequences:

- **Readers never block writers**, and writers never block readers.
- Old versions (**dead tuples**) accumulate and must be removed by **VACUUM** (Chapter 7).
- A long-running transaction (or an idle-in-transaction session, or a replication slot, or a standby with `hot_standby_feedback`) holds back the **xmin horizon**: VACUUM cannot remove any row version newer than the oldest snapshot still in use, so tables bloat everywhere.

### InnoDB's implementation

InnoDB updates rows **in place** in the clustered index and writes the previous version to the **undo log**; each row has a hidden transaction ID and a roll pointer to its undo record. A reader whose **read view** should not see the latest version follows the roll pointer chain back through undo records to reconstruct the right version. The purge thread removes undo records no read view needs. A long transaction makes undo chains long (slow reads) and history length large.

| | PostgreSQL | InnoDB | Oracle |
|---|---|---|---|
| Where old versions live | In the table (new tuple per update) | Undo log (rows updated in place) | Undo segments |
| Cleanup | VACUUM | Purge threads | Automatic undo retention |
| Cost of updates | New tuple + index entries (unless HOT) | In-place + undo record | In-place + undo |
| Failure mode | Table and index bloat | Undo growth, slow consistent reads, "snapshot too old" (Oracle) |

## Fixing the classic concurrency bugs

### Lost updates

```sql
-- WRONG: read-modify-write in the application
SELECT stock FROM products WHERE id = 7;           -- both transactions read 1
UPDATE products SET stock = 0 WHERE id = 7;         -- both write 0; two orders, one item

-- RIGHT (1): atomic update with a condition
UPDATE products SET stock = stock - 1 WHERE id = 7 AND stock >= 1;   -- check affected row count = 1

-- RIGHT (2): lock the row first
BEGIN;
SELECT stock FROM products WHERE id = 7 FOR UPDATE;
UPDATE products SET stock = stock - 1 WHERE id = 7;
COMMIT;

-- RIGHT (3): optimistic concurrency with a version column
UPDATE products SET stock = 0, version = version + 1 WHERE id = 7 AND version = 41;   -- 0 rows → retry
```

ORMs implement option 3 as optimistic locking (`@Version` in JPA, `lock_version` in Rails).

### Write skew

The on-call example: each transaction checks `SELECT count(*) FROM doctors WHERE on_call` (2), then updates its own row. Under snapshot isolation (PostgreSQL Repeatable Read, Oracle Serializable), both succeed. Fixes:

- Use **Serializable** (PostgreSQL SSI detects the read-write dependency cycle and aborts one with `could not serialize access`) and **retry** serialization failures — the application must have a retry loop.
- Lock what you read: `SELECT ... FROM doctors WHERE shift_id = 9 FOR UPDATE`.
- Materialize the conflict: a row representing the shift that every transaction updates.
- Use constraints where possible: unique indexes, exclusion constraints (`EXCLUDE USING gist (room WITH =, during WITH &&)` prevents double-booked rooms without any locking logic in the application).

### Uniqueness and "check then insert"

`SELECT ... WHERE email = ?` followed by `INSERT` races under every level below Serializable. Use a **unique constraint** and handle the violation, or `INSERT ... ON CONFLICT (email) DO NOTHING / DO UPDATE` (PostgreSQL) / `INSERT ... ON DUPLICATE KEY UPDATE` (MySQL). Idempotency keys in APIs (Book 06) rely on exactly this.

## Serializable in practice

PostgreSQL SSI adds modest overhead (tracking read dependencies with predicate locks) and aborts some transactions that would have been safe (false positives). It is a reasonable default for financial and inventory logic when combined with:

- Short transactions (less overlap, fewer aborts).
- A generic retry wrapper for SQLSTATE `40001` (serialization failure) and `40P01` (deadlock), with a few attempts and jittered backoff.
- Declaring read-only transactions `READ ONLY` (they can avoid some aborts; `SERIALIZABLE READ ONLY DEFERRABLE` never aborts).

CockroachDB runs Serializable by default; Spanner provides external consistency (strict serializability) using TrueTime (Book 22).

## Monitoring locks and long transactions

```sql
-- who is blocking whom
SELECT blocked.pid AS blocked_pid, blocked.query AS blocked_query,
       blocking.pid AS blocking_pid, blocking.query AS blocking_query,
       now() - blocking.xact_start AS blocking_xact_age
FROM pg_stat_activity blocked
JOIN LATERAL unnest(pg_blocking_pids(blocked.pid)) AS b(pid) ON true
JOIN pg_stat_activity blocking ON blocking.pid = b.pid;

-- long-running and idle-in-transaction sessions (hold back VACUUM, hold locks)
SELECT pid, state, now() - xact_start AS xact_age, left(query, 60)
FROM pg_stat_activity
WHERE xact_start IS NOT NULL ORDER BY xact_start LIMIT 10;
```

Safety settings: `idle_in_transaction_session_timeout` (e.g., 60 s), `statement_timeout` per role or application, `lock_timeout` for migrations, and `transaction_timeout` (PostgreSQL 17+).

## What comes next

One database server has limits on capacity and availability. Chapter 6 covers replication, failover, backups and partitioning: how to copy and split data while controlling data loss and recovery time.

!!! summary "Chapter summary"
    - Anomalies: dirty, non-repeatable and phantom reads, lost updates, write skew, read skew. Isolation level names differ in meaning between databases.
    - PostgreSQL: Read Committed default, Repeatable Read = snapshot isolation, Serializable = SSI. InnoDB: Repeatable Read default with next-key/gap locks.
    - Row locks (FOR UPDATE/SHARE, NOWAIT, SKIP LOCKED) and table locks; DDL lock queues can stall applications — use lock_timeout and online migration techniques.
    - Deadlocks come from inconsistent lock order; prevent with ordering and short transactions; retry victims.
    - MVCC keeps versions so readers and writers do not block each other: PostgreSQL stores versions in the table (VACUUM), InnoDB in undo logs (purge); long transactions hurt both.
    - Fix lost updates with atomic conditional updates, row locks or optimistic versioning; fix write skew with Serializable plus retries, explicit locks, materialized conflicts or constraints; use unique constraints and upserts instead of check-then-insert.

!!! exercise "Exercises"
    1. In two `psql` sessions, reproduce a lost update under Read Committed, then fix it three ways (conditional update, FOR UPDATE, version column).
    2. Reproduce the on-call write skew under Repeatable Read; then run it under Serializable and observe the serialization failure.
    3. Build a job queue with `FOR UPDATE SKIP LOCKED` and run 8 concurrent workers; verify each job is processed exactly once.
    4. Reproduce a DDL lock queue stall (long SELECT + ALTER TABLE + new queries) and show how `lock_timeout` prevents it.
    5. Create a deadlock between two sessions, read the server log entry, and fix it by ordering updates.

!!! quiz "Quiz"
    1. What does `READ COMMITTED` allow in PostgreSQL that `REPEATABLE READ` prevents?
    2. How does PostgreSQL decide whether a row version is visible to a transaction?
    3. Why does MVCC need VACUUM, and what happens if a long-running transaction stays open for hours?
    4. Two transactions update the same row at `REPEATABLE READ`. What happens to the second?
    5. When would you use `SELECT ... FOR UPDATE SKIP LOCKED`?
