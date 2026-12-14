# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## HTTP and API Design

**Checkpoint.** Precise status codes and pagination are what interviewers listen for in API design.

1. GET, PUT, DELETE (and HEAD, OPTIONS) are idempotent; POST and PATCH are not by default. Clients and proxies can safely retry idempotent requests; for POST use idempotency keys.
2. 400 malformed request; 401 not authenticated; 403 authenticated but not allowed; 404 not found (or hidden); 409 conflict with current state (duplicate, version mismatch); 422 well-formed but failed validation.
3. Offsets get slower with depth (the database skips rows) and skip or repeat items when rows are inserted or deleted; a cursor continues from a stable position using an index.
4. Sessions are easy to revoke and keep tokens off the client; they need a session store. JWTs are stateless and work across services but are hard to revoke before expiry. For web apps, sessions in HttpOnly cookies are usually simpler and safer.
5. Version in the URL or a header, keep old versions running with a deprecation period. Breaking changes: removing or renaming fields, changing types or meanings, adding required inputs, changing error codes.

## Databases and SQL

**Checkpoint.** Equality columns first, then range or sort columns: that is why column order matters.

1. `(status, created_at)`: equality on `status` first narrows to one range, and `created_at` order within it serves both the range filter and the sort without a separate sort step.
2. Two transactions read a balance of 100, each adds 10 and writes 110; one update is lost. Use atomic updates (`SET balance = balance + 10`), `SELECT ... FOR UPDATE`, or optimistic locking with a version column.
3. When reads that need joins are too slow or frequent; it costs extra storage and keeping copies consistent on every write.
4. Every insert and update must also update the index. Measure query frequency and speedup versus write volume; check with real query statistics (`pg_stat_statements`).
5. A user saves a change and immediately sees old data (read-your-writes violation). Read from the primary for a short time after a user's write, or route that user's reads to the primary.

## Node.js, Caching, Queues and Performance

**Checkpoint.** One blocking request delays every other request on the same event loop.

1. Parsing is synchronous on the main thread, blocking the event loop. Limit body size, stream-parse large inputs, or move processing to a worker or a background job.
2. Cache stampede. Request coalescing (single flight), early probabilistic refresh, stale-while-revalidate, or a lock so one request rebuilds while others wait or serve stale data.
3. The message is redelivered and the card could be charged twice. Use an idempotency key with the payment provider and record processed message IDs in the same transaction as the effect.
4. Averages hide the slow tail that many users hit (each page makes many requests); p99 shows the experience of the slowest 1% and reveals queueing and GC pauses.
5. When the caller needs an immediate answer to continue (a synchronous read), or when ordering and simplicity matter more than decoupling; queues add latency and operational complexity.

## Distributed Systems and System Design Cases

**Checkpoint.** Deduplication and per-provider limits are the parts most candidates forget in notification design.

1. 100 M × 12 × 5 = 6 billion links × 500 B = 3 TB, plus indexes and replication (×3 or so, about 9–10 TB).
2. A sender cannot distinguish a lost message from a lost acknowledgement, so it must retry (at-least-once) or not (at-most-once). Systems achieve effectively-once processing with idempotent consumers and deduplication.
3. Keys map to positions on a ring; adding a node takes over only the keys between it and its predecessor (about 1/N of keys), instead of remapping almost everything as `hash mod N` does.
4. Assign a per-conversation sequence number at a single authority (the conversation's partition owner or a database sequence), and have clients sort and detect gaps by it.
5. Use local counters per node with periodic sync to a central store (fast, approximately accurate) or a central Redis check per request (accurate, adds latency and a dependency); token buckets sharded by key with local batching are a common compromise.

## DevOps, Cloud and Security

**Checkpoint.** Specific evidence and systemic follow-ups are what make an incident story credible.

1. Check memory limits and kill events (`kubectl describe`, exit code 137), graph memory over time for steady growth (leak) versus spikes (large requests), take heap snapshots, and compare runtime heap limits with the container limit.
2. Blue-green switches all traffic to a full new environment at once (fast rollback, double capacity). Canary moves a small percentage first and watches metrics (limits blast radius, needs good metrics). Canary for risky changes at scale; blue-green when instant full switch and rollback matter.
3. Symptoms measure user impact directly; high CPU may not hurt users, and many real failures (bad deploys, dependency errors) show no CPU change. Burn-rate alerts page only when the error budget is at risk.
4. Security groups not allowing the function's subnet to the database port, wrong subnets or route tables, or connection exhaustion; also missing NAT/VPC endpoints if it also calls AWS APIs.
5. Store it in AWS Secrets Manager, give the pod an IAM role through IRSA or EKS Pod Identity, sync it with External Secrets Operator or the CSI driver, and enable automatic rotation with applications reloading credentials.
