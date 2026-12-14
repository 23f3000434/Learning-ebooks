# Site Reliability Engineering: SLOs, Error Budgets and Alerting

## The problem

The on-call engineer receives 140 alerts a week. Most are "CPU > 80%" or "pod restarted", and nobody acts on them. Meanwhile a real outage, where checkout fails for 3% of users, goes unnoticed for 40 minutes, because no alert measures what users experience. Product wants features shipped faster, and operations wants fewer changes. Site Reliability Engineering, as developed at Google, replaces arguments about reliability with measurable objectives, budgets and alerts that fire when users are actually harmed.

## First principle: define reliability from the user's point of view as service level objectives, accept a small budget of unreliability, spend it deliberately on change, and page humans only when the budget is being consumed fast enough to matter

## SLIs, SLOs and SLAs

- **SLI** (service level indicator): a measured ratio of good events to valid events, from the user's perspective.
- **SLO** (service level objective): a target for an SLI over a window, for example 99.9% of checkout requests succeed over 30 days.
- **SLA** (service level agreement): a contractual promise with consequences, such as credits. SLAs should be looser than internal SLOs, so that you have warning before you breach them.

Common SLI types:

| SLI | Definition (good / valid) | Measured at |
|---|---|---|
| Availability | Requests not failing with 5xx (or timeouts) / all requests | Load balancer or service mesh logs, server metrics |
| Latency | Requests faster than threshold (e.g. 300 ms) / all requests | Server histograms (Book 30, Chapter 3) |
| Freshness | Data updated within N minutes / all reads or time | Pipelines (Book 28) |
| Correctness | Correct outputs / sampled outputs | Probers, reconciliation jobs |
| Throughput / completeness | Records processed / records received | Batch and streaming jobs |

Guidelines:

- **Measure as close to the user as practical.** Load balancer metrics include requests that never reached your service. **Synthetic probes** (black-box checks of key journeys from multiple regions) catch DNS, CDN and certificate failures that server metrics miss. Real-user monitoring covers the client side (Book 04).
- **Focus on critical user journeys**: log in, search, add to cart, check out, pay. A few well-chosen SLOs beat dozens.
- **Exclude invalid events** explicitly, for example 4xx client errors and health checks. Do not exclude events just to make the numbers look good.

```promql
# availability SLI over 30 days for the checkout API (Prometheus)
sum(rate(http_requests_total{service="checkout", code!~"5..", route!="/healthz"}[30d]))
/
sum(rate(http_requests_total{service="checkout", route!="/healthz"}[30d]))

# latency SLI: fraction of requests under 300 ms (histogram bucket le="0.3")
sum(rate(http_request_duration_seconds_bucket{service="checkout", le="0.3"}[30d]))
/
sum(rate(http_request_duration_seconds_count{service="checkout"}[30d]))
```

## Choosing SLO targets

Each additional "nine" costs far more. The allowed unreliability:

| SLO | Downtime / bad minutes per 30 days | Per year |
|---|---|---|
| 99% | 7.2 hours | 3.65 days |
| 99.5% | 3.6 hours | 1.83 days |
| 99.9% | 43.2 minutes | 8.76 hours |
| 99.95% | 21.6 minutes | 4.38 hours |
| 99.99% | 4.32 minutes | 52.6 minutes |
| 99.999% | 26 seconds | 5.26 minutes |

How to choose:

- **Users cannot perceive reliability beyond that of their own connection and device.** Mobile networks and home Wi-Fi fail more often than 99.99%. Above some level, extra reliability is invisible to users and costs feature velocity.
- **Dependencies cap you.** A service can rarely exceed the availability of its critical dependencies in series (Book 30, Chapter 2).
- **Start from current performance** and user expectations, and adjust. An SLO you always meet by a wide margin is too loose to guide decisions. One you never meet is ignored.
- 99.99% requires automated failover within minutes, multi-zone or multi-region architecture, and careful change management (Chapter 4). Agree on that cost before committing to it.

## Error budgets

The **error budget** is 1 − SLO: the amount of unreliability allowed. A 99.9% SLO over 30 days with 100 million requests allows 100,000 failed requests, or about 43 minutes of full downtime.

An **error budget policy** agreed between product and engineering turns the budget into decisions:

- **Budget remaining**: ship features at normal speed. Use the budget for risky changes, experiments and planned maintenance.
- **Budget exhausted** in the window: freeze non-critical releases. Shift engineering effort to reliability work (fixing the causes of recent incidents, adding tests, improving rollouts) until the budget recovers.
- **A single incident** consuming more than about 20% of the budget requires a postmortem with tracked action items.

The budget aligns incentives. Developers own reliability because outages slow their own releases, and SREs accept change because the budget allows it. It also makes clear that 100% is the wrong target. A service that never fails is either over-engineered or not changing.

## Alerting on SLOs: burn rates

Alerting on causes (CPU, memory, restarts) produces noise. Alerting on raw error rates ("errors > 1% for 5 minutes") misses slow burns and pages on brief blips. **Burn-rate alerts** measure how fast the error budget is being consumed relative to the rate that would exactly exhaust it by the end of the window:

```text
burn rate = observed error rate / (1 − SLO)

99.9% SLO → budget error rate 0.1%
error rate 1.44% → burn rate 14.4 → the 30-day budget would be gone in 30/14.4 ≈ 2.1 days
```

Budget consumed by a sustained burn:

```text
budget fraction consumed = burn rate × duration / window
14.4 × 1 h / 720 h = 2%     6 × 6 h / 720 h = 5%     1 × 72 h / 720 h = 10%
```

The **multi-window, multi-burn-rate** scheme from Google's SRE Workbook:

| Severity | Burn rate | Long window | Short window | Budget consumed when it fires |
|---|---|---|---|---|
| Page | 14.4 | 1 h | 5 min | 2% |
| Page | 6 | 6 h | 30 min | 5% |
| Ticket | 1 | 3 days | 6 h | 10% |

The long window ensures that a significant amount of budget was actually consumed, which filters out blips. The short window ensures that the problem is **still happening**, so the alert resets quickly after recovery.

```yaml
# Prometheus rule (recording rules for error ratios over each window assumed)
- alert: CheckoutErrorBudgetBurnFast
  expr: |
    (job:checkout_error_ratio:rate1h > (14.4 * 0.001))
    and
    (job:checkout_error_ratio:rate5m > (14.4 * 0.001))
  labels: { severity: page }
  annotations:
    summary: "Checkout burning error budget 14.4x (2% of 30-day budget per hour)"
    runbook: "https://runbooks.internal/checkout/error-budget-burn"
    dashboard: "https://grafana.internal/d/checkout-slo"
```

Tools such as Sloth, Pyrra, OpenSLO, Google Cloud SLO monitoring, Datadog SLOs, Nobl9 and Grafana SLO generate these rules from SLO definitions.

### Alerting principles

- **Page only for urgent, user-affecting, actionable conditions.** Everything else becomes a ticket, a dashboard or nothing.
- Every page links to a **runbook** with diagnosis steps and mitigations, and to a dashboard.
- Keep cause-based alerts only for imminent failures that SLOs cannot see in time: a disk filling within hours (`predict_linear`, Book 30, Chapter 5), certificates expiring within 14 days, replication lag growing, backups failing.
- **Measure alert quality**: pages per on-call shift (Google targets at most about 2 incidents per 12-hour shift), the fraction of pages that were actionable, and time to acknowledge. Delete or fix alerts that are not acted on.
- Route alerts to the **owning team** with clear ownership metadata (Book 27, Chapter 6).

## Observability for SRE

SLOs tell you **that** users are affected. Observability tells you **why** (Book 07):

- **Metrics** for SLIs, saturation and trends. RED (rate, errors, duration) for services and USE (utilization, saturation, errors) for resources.
- **Traces** (OpenTelemetry) to locate which hop in a request path is failing or slow.
- **Logs** with trace IDs for detailed context.
- **Profiles** (continuous profiling) for CPU and memory causes.
- **Events**: deployments, configuration changes and feature-flag flips annotated on dashboards. "What changed?" is the first question in most incidents.

At scale, control **cardinality and cost**:

- avoid unbounded labels (user IDs, request IDs) in metrics;
- sample traces intelligently, with tail-based sampling that keeps errors and slow traces;
- tier log retention;
- use the OpenTelemetry Collector to process, filter and route telemetry before it reaches expensive backends.

## Toil and engineering time

**Toil** is manual, repetitive, automatable operational work that scales with the size of the service and has no lasting value. Examples are restarting stuck jobs, hand-provisioning accounts and manually rotating certificates. Google's SRE guideline caps toil at 50% of an SRE's time, and the rest goes to engineering work that reduces future toil:

- automation, including self-service portals and operators (Chapter 1);
- eliminating the root causes of repeated manual fixes;
- better defaults in platforms (Chapter 6).

Track toil explicitly, for example by tagging tickets and estimating hours. Toil that grows faster than the team is a scaling failure.

## Release engineering and change management

Because changes cause most incidents (Chapter 4), reliable change processes are SRE work:

- small, frequent changes (Book 27, Chapter 6 — DORA);
- automated canary analysis, and progressive rollouts across cells and regions with bake times;
- feature flags to decouple deploy from release, with instant kill switches;
- fast, tested rollback (Book 08), with configuration changes treated exactly like code changes: reviewed, versioned, canaried;
- **change freezes** around peak business events (festival sales, Black Friday), backed by error budget policy;
- production readiness reviews for new services: SLOs, dashboards, alerts, runbooks, capacity plan, rollback plan, dependency analysis, load test results and on-call ownership.

!!! summary "Chapter summary"
    - SLIs measure good/valid events from the user's perspective; SLOs set targets over windows; SLAs are looser contracts; measure near users with probes and RUM, focusing on critical journeys.
    - Each extra nine is costly (99.9% = 43.2 min/30 days; 99.99% = 4.32 min); targets are bounded by users' networks and dependencies, and should be tight enough to guide decisions.
    - Error budgets (1 − SLO) with an agreed policy balance velocity and reliability: spend when available, freeze and fix when exhausted.
    - Burn-rate alerting (burn = error rate / budget rate) with multi-window thresholds — 14.4× over 1 h/5 min and 6× over 6 h/30 min for pages, 1× over 3 days for tickets — pages only on meaningful budget consumption.
    - Page only for urgent, actionable, user-affecting issues with runbooks; keep a few predictive cause alerts; measure alert quality; use metrics, traces, logs, profiles and change events with controlled cardinality.
    - Cap and reduce toil through automation; make change safe with small releases, canaries, flags, tested rollback, freezes and production readiness reviews.

!!! exercise "Exercises"
    1. Define availability and latency SLIs and SLOs for two critical user journeys of a system you work on, with PromQL (or your monitoring tool's) queries.
    2. Write an error budget policy for your team and get product and engineering agreement on it.
    3. Implement multi-window burn-rate alerts with Sloth or Pyrra and test them by injecting errors at rates that should and should not page.
    4. Audit last month's alerts: classify each as actionable or not, and delete or downgrade the noisy ones.
    5. Measure your team's toil for two weeks and automate the largest item.
