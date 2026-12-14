# Statistics for Performance, Capacity and Experiments

## The problem

A dashboard says average latency is 60 ms. Users complain about slowness anyway. A benchmark shows that a new version is 3% faster, and nobody knows whether that is real or noise. A capacity plan says the service will handle peak traffic, and then it collapses at 75% CPU. Engineers use statistics every day, usually without the tools to do it correctly. This chapter covers the statistics that matter for systems work, with numbers computed for this book.

## First principle: describe distributions, not single numbers — use percentiles for skewed data, quantify uncertainty before claiming a difference, and use queueing relationships to understand why latency explodes as utilization approaches 100%

## Describing data: mean, median, percentiles

For 100,000 simulated request latencies drawn from a log-normal distribution with a median of 50 ms, a realistic shape for service latencies:

| Statistic | Value |
|---|---|
| Mean | 59.9 ms |
| Median (p50) | 50.0 ms |
| p95 | 134.7 ms |
| p99 | 204.2 ms |
| p99.9 | 319.0 ms |

The mean sits above the median because the long right tail pulls it up. The mean also says nothing about the tail. One request in a hundred takes four times the median, and one in a thousand more than six times.

Why the tail matters more than it seems:

- **Users make many requests.** A page that triggers 50 backend calls, or a session with 50 page loads, almost certainly includes several tail requests. The p99 is a common experience, not a rare one.
- **Fan-out amplifies tails.** If a request fans out to 100 servers in parallel and must wait for all of them, the probability that at least one responds slower than its p99 is 1 − 0.99¹⁰⁰ = **63.4%**. With 10 servers it is 9.6%. "The Tail at Scale" (Dean and Barroso, 2013) describes how Google mitigates this with hedged requests and tied requests (Book 22).

Rules for working with percentiles:

- **You cannot average percentiles.** The mean of each server's p99 is not the fleet's p99. Aggregate the raw data, or use mergeable structures: histograms with fixed buckets (Prometheus), HDR histograms, t-digest, or DDSketch (Book 07).
- **Percentiles need enough samples.** A p99.9 computed from 500 requests is based on less than one sample.
- **Report a percentile together with the window and the count**: "p99 = 204 ms over 5 minutes, 1.2M requests".
- **Watch for coordinated omission.** Load generators that wait for each response before sending the next request do not send requests while the system is stalled, so they under-report tail latency (Book 07).

### Spread

- **Variance** is the average squared deviation from the mean. The **standard deviation** σ is its square root, in the original units.
- For a normal distribution, about 68% of values fall within ±1σ, 95% within ±2σ and 99.7% within ±3σ. For skewed data, "mean ± 2σ" can produce negative latencies and is meaningless.
- **Coefficient of variation** (σ / mean) compares variability across metrics of different scales. A benchmark with a CV of 10% cannot reliably detect a 3% change without many runs.
- **Median absolute deviation** and the **interquartile range** (p75 − p25) are robust measures of spread, much less affected by outliers.

### Histograms and heatmaps

Plot distributions instead of summaries. A **bimodal** latency histogram, with two peaks, usually means two different code paths, such as cache hits and misses, two backend versions, or GC pauses. An average hides this completely. **Latency heatmaps**, with time on the x-axis, latency buckets on the y-axis and colour for counts, show changes in shape over time. Grafana's heatmap panels with Prometheus histograms are the standard tool.

## Sampling and uncertainty

A statistic computed from a sample estimates the true value. Its uncertainty shrinks with the square root of the sample size.

- **Standard error of a mean**: SE = σ / √n. For example, a benchmark with σ = 20 ms over n = 400 runs has a standard error of 20/√400 = 1.0 ms. A 95% confidence interval for the mean is roughly mean ± 2 ms.
- **Proportions**: SE = √(p(1 − p)/n). Estimating an error rate near 1% from 10,000 requests gives SE ≈ 0.1 percentage points.
- To halve the uncertainty, you need **four times** the data.

The **central limit theorem** says that means of many independent samples are approximately normally distributed, even when the underlying data is skewed. That is why confidence intervals for means and for A/B test differences work (Book 29, Chapter 6), even though individual latencies are log-normal.

### Is the difference real?

To compare two versions in a benchmark or an experiment:

1. Run **both versions several times**, interleaved, on the same hardware. Use separate processes or forks (JMH forks, Book 26, Chapter 5), and randomize the order.
2. Compute each version's mean and standard error, or better, the **confidence interval of the difference**.
3. If the interval of the difference includes zero, you have not shown a difference.
4. For skewed data, compare **medians or percentiles with bootstrap confidence intervals**: resample the data with replacement many times and compute the statistic each time. The spread of the resampled statistics estimates its uncertainty. `scipy.stats.bootstrap` does this.

```python
import numpy as np
from scipy import stats

old = np.array(old_latencies_ms)
new = np.array(new_latencies_ms)
res = stats.bootstrap((old, new), lambda a, b: np.percentile(b, 99) - np.percentile(a, 99),
                      n_resamples=10_000, vectorized=False, method="percentile")
print(res.confidence_interval)     # e.g. (-14.2, -3.1): p99 improved by 3-14 ms with 95% confidence
```

Tools such as `hyperfine` for command-line benchmarks, `benchstat` for Go benchmarks and JMH report uncertainty automatically. Use them, and treat any performance claim without error bars as unverified.

### Statistical significance and its misuse

A **p-value** is the probability of seeing a difference at least as large as the observed one **if there were no real difference**. It is not the probability that the result is true, and a "significant" result can still be too small to matter. Practical guidance:

- Decide in advance what size of difference matters (the minimum detectable effect) and the sample size needed to detect it.
- Report effect sizes with confidence intervals.
- Every additional comparison you make increases the chance of a false positive. Twenty metrics compared at p < 0.05 will usually produce one "significant" result by chance (Book 29, Chapter 6).

## Correlation, regression and causation

**Correlation** measures linear association, from −1 to +1. **Linear regression** fits y ≈ a + b·x by least squares.

Fitting response time against payload size for five measurements (10, 20, 30, 40 and 50 KB taking 12.1, 15.9, 20.2, 23.8 and 28.0 ms) gives:

```text
latency ≈ 8.09 ms + 0.397 ms/KB × size      R² = 0.9994
prediction for 80 KB: 39.8 ms
```

The intercept, 8.09 ms, is fixed overhead (connection handling, routing). The slope is the cost per KB. R² near 1 means the line explains almost all variation in this range. Extrapolating far beyond the measured range, for example to 10 MB, is unreliable, because other effects such as buffering, memory and network congestion appear.

**Correlation is not causation.** CPU usage and error rates both rise during traffic peaks, but CPU does not cause the errors. Both are caused by load, a **confounder**. To establish cause:

- run controlled experiments (A/B tests, canary comparisons);
- change one thing at a time;
- use a mechanism: an explanation of *how* A causes B that you can verify, for example "the new query plan does a sequential scan".

**Simpson's paradox**: a trend can reverse when data is split into groups. For example, a new checkout can have a higher conversion rate on both mobile and desktop yet a lower overall rate, because it shifted traffic toward mobile, which converts less. Always check segments, and understand the mix.

## Queueing theory: why systems fall over

### Little's law

For any stable system:

```text
L = λ × W
average number in the system = arrival rate × average time in the system
```

It needs no assumptions about distributions, and it has many uses:

- A service receiving 2,000 requests/s with an average latency of 150 ms has 2,000 × 0.15 = **300 requests in flight** on average. That sets the minimum number of threads or connections needed if each request occupies one (Book 26, Chapter 3).
- A database connection pool where queries hold a connection for 20 ms at 1,000 queries/s needs at least 20 connections busy on average, plus headroom.
- A queue with 50,000 messages drained at 1,000/s means a 50-second wait for new messages.

### Utilization and latency

For a single server with random (Poisson) arrivals and exponential service times, the M/M/1 queue, the average time in the system is:

```text
W = S / (1 − ρ)       S = service time, ρ = utilization (arrival rate × S)
```

| Utilization ρ | Average time W (in units of S) |
|---|---|
| 50% | 2 × S |
| 75% | 4 × S |
| 90% | 10 × S |
| 95% | 20 × S |
| 99% | 100 × S |

Latency rises slowly up to about 70% utilization and then explodes. This is why services slow down sharply near saturation, why capacity plans target 50–70% utilization at peak, and why a small traffic increase can turn a healthy system into an outage. Real systems are not exactly M/M/1. Multiple servers (M/M/c) behave better at the same utilization, and variability in arrivals or service times makes things worse (Kingman's formula). The hockey-stick shape is universal.

Consequences for design:

- **Leave headroom**, and autoscale before you reach high utilization (Book 08).
- **Reduce variability**: cap request sizes, isolate slow request types into separate queues (bulkheads), and break large batch requests apart.
- **Bound queues and shed load.** When arrival rate exceeds capacity, queues grow without limit and every request becomes slow. Rejecting excess requests quickly (returning 429 or 503) keeps latency acceptable for the rest (Books 06 and 07).

### The Universal Scalability Law

Adding machines does not scale linearly. Neil Gunther's **Universal Scalability Law** models throughput with N workers:

```text
X(N) = λN / (1 + σ(N − 1) + κN(N − 1))
σ = contention (serialized fraction, as in Amdahl's law — Book 23)
κ = coherency cost (cross-node coordination, cache coherence)
```

With κ > 0, throughput eventually **decreases** as more nodes are added, because coordination costs grow quadratically. Fitting σ and κ to measurements from load tests at several sizes predicts where adding capacity stops helping. Typical causes are lock contention, distributed consensus and chatty cluster protocols.

## Capacity planning

A practical procedure:

1. **Measure the cost per unit of work** under load tests: CPU-seconds per request, bytes per request, IOPS per transaction. Measure each important endpoint separately, because they differ.
2. **Forecast demand**: peak requests per second from historical growth and seasonality (sales events, month-end, cricket matches). Plan for peak, not average. Peaks are often 3–10× the daily average.
3. **Find the bottleneck resource** (USE method, Book 07) and its safe utilization target, for example 60% CPU or 70% connection-pool usage.
4. **Compute capacity**: instances needed = peak load × cost per request / (capacity per instance × target utilization). Then add N+1 or N+2 redundancy for failures and deployments, and zone failure headroom. If one of three zones fails, the other two must carry everything.
5. **Validate with load tests** at the planned peak, and re-plan after significant releases.

Worked example:

- Peak: 6,000 requests/s.
- Cost: 4 ms of CPU per request, which is 24 CPU-seconds per second.
- Target: 60% CPU, so each 8-vCPU instance provides 4.8 usable CPUs. That gives 24 / 4.8 = **5 instances**.
- Zone redundancy: to survive the loss of one of three zones, the remaining two zones must carry everything, so provision 5 × 3/2 = 7.5, rounded up to **8 instances** spread 3 + 3 + 2 across the zones. Losing a zone with 3 still leaves the 5 that are needed.
- Add one more for rolling deploys, for **9 instances**.
- Check other limits: database connections (9 × pool size ≤ database maximum, Book 26, Chapter 6) and downstream rate limits.

!!! summary "Chapter summary"
    - Latency distributions are skewed: report p50/p95/p99/p99.9 with windows and counts; fan-out makes tails common (100-way fan-out sees a p99 event 63% of the time); never average percentiles — use mergeable histograms and sketches.
    - Variance and standard deviation suit symmetric data; use IQR and MAD for skewed data; plot histograms and heatmaps to see bimodality and shape changes.
    - Uncertainty shrinks with √n; compare versions with interleaved repeated runs and confidence intervals (bootstrap for percentiles); p-values do not measure importance; beware multiple comparisons.
    - Regression quantifies relationships (latency = 8.09 ms + 0.397 ms/KB); correlation is not causation; confounders and Simpson's paradox require experiments and segmentation.
    - Little's law (L = λW) sizes concurrency; queueing delay grows as S/(1 − ρ), exploding beyond ~70–80% utilization; reduce variability, bound queues, shed load; USL shows when adding nodes stops helping.
    - Capacity planning: cost per request × forecast peak ÷ (instance capacity × target utilization), plus zone and deployment redundancy, validated by load tests.

!!! exercise "Exercises"
    1. Export a day of request latencies (or simulate log-normal data) and compute mean, p50, p95, p99 and p99.9; plot a histogram and explain the differences.
    2. Benchmark two implementations of a function with 30 interleaved runs each and compute a bootstrap confidence interval for the difference in medians.
    3. Use Little's law to compute required thread-pool and connection-pool sizes for one of your services from real traffic and latency.
    4. Load-test a service at 30%, 50%, 70%, 85% and 95% CPU and plot p99 latency against utilization; compare the curve with the M/M/1 formula.
    5. Produce a capacity plan for a service's next annual peak event, including zone failure and deployment headroom.
