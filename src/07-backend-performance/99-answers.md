# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## Performance Fundamentals: Latency, Throughput and Queues

**Checkpoint.** 20 ms, 50 ms, 100 ms, 200 ms. Near full utilisation, small load increases cause large latency jumps, and bursts have no room.

1. Little's Law: L = λ × W = 2,000 × 0.15 = 300 in progress. Connections: 2,000 × 0.04 = 80 busy on average (so a pool much smaller than 80 would queue).
2. Amdahl: speedup = 1 / (0.1 + 0.9/8) = 1 / 0.2125 ≈ 4.7. With unlimited cores: 1 / 0.1 = 10.
3. The average mixes many fast requests with a few very slow ones; users who hit the slow 1% (or pages making many calls) suffer, and the average barely moves when the tail gets worse.
4. Utilisation: CPU busy % or disk busy %. Saturation: run-queue length, connection waits or I/O queue depth. Errors: failed queries, deadlocks, connection errors.
5. Only the 10% CPU part gets faster: 0.9 + 0.1/2 = 0.95 of the original time, a 5% saving.

## Profiling Node.js: CPU, Event Loop and Memory

**Checkpoint.** Improvement should be measured with the same load before and after, not guessed from the code.

1. Occasional long synchronous tasks block the loop (CPU is low on average but the blocks are long). Use a CPU profile during the spikes, or `--trace-event`/diagnostics to find long tasks and GC pauses.
2. Parse less (request only needed fields, paginate), use streaming parsers for large payloads, cache parsed results, or move parsing to a worker for huge documents.
3. Take snapshots at two times and compare objects allocated between them: which constructor counts keep growing, and the retainer path that keeps them alive (often a cache, listener array or closure).
4. The main thread no longer runs it, so the event loop keeps serving other requests; only the request that needs the result waits.
5. Only when profiling shows that code is a significant share of time on a hot path, and the change is measured to help.

## Database Performance and Query Optimization

**Checkpoint.** Big differences between estimated and actual rows usually mean stale statistics or correlated columns.

1. The index is on `email`, not on `lower(email)`, so it cannot match the expression. Create an expression index on `lower(email)`, or store emails normalised (and use `citext`).
2. The database still reads and discards 100,000 rows to find the offset. Use keyset pagination: `WHERE (created_at, id) < ($1, $2) ORDER BY created_at DESC, id DESC LIMIT 20`.
3. Statistics are stale or misleading, so the planner chose a plan for small inputs. Run `ANALYZE` on the table (and consider extended statistics for correlated columns).
4. More disk and memory reads (and TOAST decompression), more network transfer and more parsing in the application; it can also prevent index-only scans.
5. Lock contention: many transactions update the same row and wait for each other. Confirm with `pg_stat_activity` wait events (`Lock`) and `pg_locks`; fix by shortening transactions or spreading the hot row (for example sharded counters).

## I/O, Network, Caching and Concurrency Optimizations

**Checkpoint.** Concurrency turns the sum of waits into the maximum; caching removes the wait entirely for repeated data.

1. TCP handshake (1 RTT) plus TLS 1.3 (1 RTT) ≈ 80 ms extra per request. Reuse connections with a keep-alive agent (pooled connections).
2. Paginate (return 20 items), select only needed fields, and compress responses (gzip/Brotli).
3. 5,000 simultaneous requests overwhelm the API (rate limits, errors) and the local process (sockets, memory). Use a concurrency limit (for example 10–20 at a time) or a batch endpoint.
4. Load only the SDK modules needed (smaller bundle), initialise outside the handler so warm invocations reuse it, use provisioned concurrency or keep-warm, and use a connection proxy (RDS Proxy) or HTTP-based database driver.
5. What changed: deploys, configuration, data volume, dependency latency; compare traces and metrics from before and after the change.

## Observability: Logs, Metrics and Traces

**Checkpoint.** Correlation is the point: a trace ID in every log line lets you move from a slow trace to its logs.

1. Cardinality explosion: 2 million time series, overwhelming the metrics backend's memory and cost. Put user IDs in logs and trace attributes, not metric labels.
2. Averages cannot be combined into percentiles and hide the tail; histograms allow p50/p95/p99 to be computed and aggregated across instances.
3. B: it measures user-visible symptoms and is actionable. High CPU may be harmless (efficient batch work) and produces noisy pages.
4. Search traces (or logs) by the trace ID associated with that request ID; with propagation (W3C trace context), every service's spans and logs share the trace ID.
5. Which functions use CPU or memory in production over time, down to the line, so you can find code-level causes and regressions without reproducing the load.

## Load Testing and Capacity Planning

**Checkpoint.** The knee is where utilisation of the bottleneck resource approaches 100% and queueing begins.

1. About 70% of 1,200 ≈ 840 requests per second per instance (use the last good point, not the failing one).
2. Repeated requests hit caches and the same database rows, giving unrealistically good results and hiding lock contention and cache misses.
3. Pre-scale before known events (or keep a higher minimum), and use faster scaling signals (requests in flight or queue depth) and faster-starting instances; shed load gracefully during the gap.
4. Memory leaks, connection or file-descriptor leaks, growing caches and queues, and performance degradation from data growth or fragmentation.
5. CI machines vary in speed; comparing to a baseline measured in the same environment detects regressions (for example +15%) without flaky absolute failures.

## Tail Latency, Overload and Garbage Collection: Measured

**Checkpoint.** Users arrive independently, so the open-loop number is what they experience.

1. The loop is blocked 5 × 50 ms = 250 ms per second, so about 25% of requests arrive during a block and wait up to 50 ms (about 25 ms on average); p99 rises to about 50 ms or more.
2. CPU was also spent accepting and holding thousands of queued connections and requests that were already too late, leaving less for useful work.
3. Almost all of it: requests answered after 1 s are discarded by clients, so with 5 s of queueing nearly every response is wasted, while clients retry and add more load.
4. At capacity, concurrency = 2,000 × 0.010 = 20 in service. Allowing 50 ms more of queueing at 2,000/s adds about 100 waiting, so a limit around 100–120 in flight; adaptive limits tune this automatically.
5. If the first replica has not answered by p95, a second copy goes to another replica; the chance both pause is small, so the tail shrinks at about 5% extra load. Do not hedge non-idempotent writes, or when slowness is caused by overload (hedging adds load).
