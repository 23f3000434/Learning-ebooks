# Observability: Logs, Metrics and Traces

## Where we are

Chapters 1–4 found and fixed performance problems in development. Production adds problems you cannot reproduce: one slow tenant, a dependency that is slow only at peak, a memory leak that takes a day. This chapter covers observability: structured logs, metrics with labels, distributed traces, correlating all three with request IDs, alerting on symptoms, dashboards and continuous profiling. Book 32 builds SLO-based alerting on top of it.

Ideas this chapter uses:

- **Structured log**: a log entry with named fields, such as JSON (Book 05, Chapter 2).
- **Histogram metric**: counts of observations in buckets (for example latency under 50 ms, 100 ms, ...), from which percentiles can be estimated.
- **Cardinality**: the number of distinct label combinations a metric has; each one is a separate time series that costs storage.

## The problem

In production you cannot attach a debugger or add `console.log` and restart. When users report "checkout is slow since this morning", you need to answer **what** is wrong, **where**, **since when**, and **for whom** — from data you already collect.

## First principle: emit enough signals to ask new questions

**Monitoring** answers questions you predicted ("is CPU high?"). **Observability** lets you answer questions you did not predict ("why are checkouts from Android users in Mumbai slow only for carts with more than 20 items?"). It comes from rich, correlated telemetry: **logs**, **metrics** and **traces** — the three pillars — joined by shared identifiers (trace IDs, request IDs, release versions).

## Logs

Logs are timestamped records of discrete events.

### Structured logging

```json
{"level":"info","time":"2026-12-11T10:15:02.120Z","service":"orders","version":"1.42.0",
 "traceId":"4bf92f3577b34da6a3ce929d0e0e4736","reqId":"r-81f2","route":"POST /api/orders",
 "status":201,"durationMs":184,"userId":"u_93a","itemCount":3,"msg":"order created"}
```

- JSON lines, one event per line, written to stdout; the platform ships them (Fluent Bit, Vector, OpenTelemetry Collector) to a store (Loki, Elasticsearch/OpenSearch, CloudWatch, Datadog).
- Consistent field names across services.
- Include **trace ID** so you can jump from a log line to the full trace.
- Levels: `error` (needs attention), `warn` (unexpected but handled), `info` (important business events), `debug` (off in production unless sampled).

### Logging hygiene

- No secrets or sensitive personal data (redact automatically).
- Do not log in hot loops; avoid logging huge objects.
- Log **events with context**, not "here 1", "here 2".
- Control volume and cost: sampling for high-volume success logs, retention policies.

## Metrics

Metrics are numeric measurements aggregated over time — cheap to store and fast to query, ideal for dashboards and alerts.

| Type | Meaning | Example |
|---|---|---|
| **Counter** | Only goes up | `http_requests_total{route,status}` |
| **Gauge** | Goes up and down | `db_pool_in_use`, `queue_depth`, `memory_bytes` |
| **Histogram** | Distribution in buckets → percentiles | `http_request_duration_seconds{route}` |

```typescript
import client from "prom-client";

const httpDuration = new client.Histogram({
  name: "http_request_duration_seconds",
  help: "HTTP request latency",
  labelNames: ["method", "route", "status"],
  buckets: [0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5],
});

app.use("*", async (c, next) => {
  const end = httpDuration.startTimer();
  await next();
  end({ method: c.req.method, route: c.req.routePath, status: String(c.res.status) });
});

app.get("/metrics", async (c) => c.text(await client.register.metrics()));
```

!!! warning "Cardinality kills metrics systems"
    Each unique combination of label values creates a separate time series. Never use unbounded values (user IDs, order IDs, full URLs with IDs, raw error messages) as labels. Use the **route template** (`/api/orders/:id`), not the actual path. Put high-cardinality details in logs and traces instead.

### What to measure

- **RED** per service/route: rate, errors, duration histograms.
- **USE** per resource: CPU, memory, event loop delay, GC, DB pool usage and wait time, queue depth and consumer lag, cache hit ratio.
- **Business metrics**: orders/minute, payment success rate, sign-ups — often the first signal that something is wrong.

Tools: **Prometheus** + **Grafana** (open source standard), managed versions (Grafana Cloud, Amazon Managed Prometheus), or commercial platforms (Datadog, New Relic, Dynatrace, Honeycomb, Chronosphere).

## Traces

A **trace** follows one request through every service and dependency it touches. It is made of **spans** (timed operations) with parent-child relationships:

```text
Trace 4bf92f... POST /api/checkout                                     [0 ─────────────── 920 ms]
 ├─ span: auth.verifySession (Redis GET)                               [2 ─ 4 ms]
 ├─ span: cart.load (SQL SELECT ...)                                   [5 ── 18 ms]
 ├─ span: pricing.calculate                                            [18 ─ 25 ms]
 ├─ span: inventory.reserve (HTTP → inventory-svc)                     [25 ──── 140 ms]
 │    └─ span: SQL UPDATE products ... (in inventory-svc)              [40 ─── 130 ms]  ← slow
 ├─ span: payments.createIntent (HTTP → provider)                      [141 ─────────── 890 ms] ← slowest
 └─ span: outbox.insert (SQL INSERT)                                   [891 ─ 905 ms]
```

Instantly you see where time goes — something logs and metrics cannot show for a single request.

### OpenTelemetry

**OpenTelemetry (OTel)** is the vendor-neutral standard for traces, metrics and logs: SDKs for every language, automatic instrumentation of popular libraries (HTTP, Express/Fastify, pg, Redis, Kafka), and the **W3C Trace Context** header (`traceparent`) to propagate trace IDs between services.

```typescript
// instrumentation.ts — load before the app (node --import ./instrumentation.js dist/index.js)
import { NodeSDK } from "@opentelemetry/sdk-node";
import { getNodeAutoInstrumentations } from "@opentelemetry/auto-instrumentations-node";
import { OTLPTraceExporter } from "@opentelemetry/exporter-trace-otlp-http";

new NodeSDK({
  serviceName: "orders",
  traceExporter: new OTLPTraceExporter({ url: process.env.OTEL_EXPORTER_OTLP_ENDPOINT }),
  instrumentations: [getNodeAutoInstrumentations()],
}).start();
```

```typescript
// custom span around business logic
import { trace } from "@opentelemetry/api";
const tracer = trace.getTracer("orders");

await tracer.startActiveSpan("pricing.calculate", async (span) => {
  span.setAttribute("cart.items", items.length);
  try { return calculate(items); } finally { span.end(); }
});
```

Send telemetry to an **OpenTelemetry Collector**, which batches, samples and exports to backends (Jaeger, Grafana Tempo, Honeycomb, Datadog, etc.).

### Sampling

Tracing every request at high volume is expensive. **Head sampling** keeps e.g. 5% of traces chosen at the start. **Tail sampling** (in the collector) decides after the trace completes — keep all errors and slow traces, sample the rest. Tail sampling gives the most useful data per dollar.

!!! challenge "Checkpoint: trace one request"
    Instrument a small service with OpenTelemetry (auto-instrumentation for HTTP and the database), send traces to a local Jaeger or Grafana Tempo, and make a request that calls the database twice. You are ready to continue if the trace shows the HTTP span with two database child spans and the same trace ID appears in your logs.

## Correlating everything

The power comes from connections:

- Logs include `traceId` → from an error log, open the trace.
- Metrics with **exemplars** link a latency spike to example trace IDs.
- Everything is tagged with `service`, `version`, `environment`, `region` → compare releases, spot regional issues.
- Frontend RUM traces can connect to backend traces (propagate `traceparent` from the browser) for end-to-end views.

## Alerting that works

- **Alert on symptoms** users feel (error rate, latency SLO burn rate, failed checkouts), not on causes (CPU 80%) — causes go on dashboards for diagnosis.
- **SLO burn-rate alerts**: page when the error budget is being consumed fast (e.g., 2% of the monthly budget in 1 hour), ticket when slowly.
- Every alert must be **actionable**, with a runbook link. Noisy alerts train people to ignore pages.
- Route by severity: page (wake someone up) only for user-impacting urgent issues.

## Dashboards

A good service dashboard, top to bottom:

1. SLO status and error budget remaining.
2. RED: request rate, error rate, latency p50/p95/p99 by route.
3. Dependencies: DB query latency and pool usage, cache hit ratio, external API latency/errors, queue lag.
4. Resources: CPU, memory, event loop delay, GC, instance count.
5. Deploy markers on every graph.

## Profiling as the fourth signal

**Continuous profiling** (Pyroscope, Parca, Datadog, Google Cloud Profiler) samples CPU and memory in production at low overhead, so you can see which functions consume CPU across the fleet and compare versions. Increasingly treated as a fourth pillar alongside logs, metrics and traces.

## What comes next

Observability shows how the system behaves under today's traffic. To know how it behaves under tomorrow's traffic, or a sale-day spike, you must test it under load. Chapter 6 covers load testing and capacity planning.

!!! summary "Chapter summary"
    - Observability = asking new questions of production through correlated logs, metrics and traces.
    - Structured JSON logs with trace IDs and redaction.
    - Metrics: counters, gauges, histograms; RED and USE; avoid high-cardinality labels.
    - Traces show where time goes per request; use OpenTelemetry with context propagation and tail sampling.
    - Alert on user-facing symptoms and SLO burn rates; dashboards for diagnosis; continuous profiling for CPU.

!!! exercise "Exercises"
    1. Add Prometheus metrics (RED histograms, DB pool gauge, event loop delay) to your API and build a Grafana dashboard (Docker Compose with Prometheus + Grafana).
    2. Add OpenTelemetry auto-instrumentation and send traces to Jaeger; find the slowest span in a checkout request.
    3. Write two SLOs for your API and burn-rate alert rules for them.

!!! quiz "Quiz"
    1. A metric `http_requests_total{user_id="..."}` is added for 2 million users. What problem does this cause, and where should user IDs go instead?
    2. Why should latency be recorded as a histogram rather than as an average gauge?
    3. Alert A fires when CPU > 80%; alert B fires when the error rate exceeds 2% for 5 minutes. Which is better to page on, and why?
    4. Logs show an error for request ID `r-81f2`. How do you find what happened in other services for the same request?
    5. What does continuous profiling show that metrics and traces cannot?
