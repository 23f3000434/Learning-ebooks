# Counting and Probability for Engineers

## The problem

How many random bits does an ID need before collisions become a real risk? With 99.9% availability per dependency, how available is a request that needs four of them? If a fraud model is 95% accurate, what fraction of flagged transactions are actually fraud? How many retries make a failure negligible, and when do retries make things worse? These questions come up constantly in system design and debugging, and intuition gets most of them badly wrong. All the numbers in this chapter were computed for the book.

## First principle: count the possible outcomes exactly (or bound them), assign probabilities under clearly stated independence assumptions, and check those assumptions — because the most damaging errors come from assuming independence where failures are correlated

## Counting

### The rules

- **Product rule**: if a choice has m options and an independent second choice has n options, there are m × n combinations. A 6-digit numeric OTP has 10⁶ = 1,000,000 values. An 8-character password over 62 alphanumeric characters has 62⁸ ≈ 2.2 × 10¹⁴.
- **Sum rule**: for disjoint alternatives, add.
- **Permutations** (order matters): arranging k of n distinct items gives n!/(n − k)!.
- **Combinations** (order does not matter): choosing k of n gives C(n, k) = n!/(k!(n − k)!). For example, C(52, 5) = 2,598,960 poker hands.

Counting drives security reasoning. An attacker with 3 attempts at a 6-digit OTP succeeds with probability 3/1,000,000 = 3 × 10⁻⁶ per session. Rate limits and lockouts are what make short OTPs safe, so they must be enforced server-side.

Counting also measures **combinatorial explosion**:

- A test matrix of 5 browsers × 4 OS versions × 3 locales × 2 themes has 120 configurations. Pairwise testing covers all pairs of values with far fewer.
- A feature with 10 independent boolean flags has 2¹⁰ = 1,024 code-path combinations, which is why flag debt matters (Book 27, Chapter 5).
- Brute-force search over subsets of n items is 2ⁿ: 2⁶⁰ ≈ 10¹⁸ is infeasible. This is why dynamic programming and heuristics exist (Book 20).

### The pigeonhole principle

If n items go into m < n boxes, some box gets at least two items. Consequences:

- **Hash collisions are unavoidable**: any hash with fixed-length output maps infinitely many inputs to finitely many values. Systems must handle collisions (hash tables chain or probe; content-addressed storage relies on collisions being astronomically unlikely, as computed below).
- **Lossless compression cannot shrink every input.** There are fewer shorter strings than strings of length n, so some inputs must grow.
- With 13 people, two share a birth month.

## Probability basics

For equally likely outcomes, P(event) = favourable / total. General rules:

- P(not A) = 1 − P(A). This is often the easiest route: compute the probability that something **never** happens, then subtract from 1.
- P(A and B) = P(A) × P(B) **if A and B are independent**.
- P(A or B) = P(A) + P(B) − P(A and B).
- **Conditional probability**: P(A | B) = P(A and B) / P(B).

### Availability of composed systems

A request that needs four dependencies **in series**, each 99.9% available and failing independently, succeeds only if all four are up:

```text
0.999⁴ = 0.99601  →  99.60% availability ≈ 35 hours of downtime per year instead of 8.8 hours for one service
```

Two **redundant** replicas, each 99% available and failing independently, fail only if both fail:

```text
1 − 0.01² = 0.9999  →  99.99%
```

The word *independently* carries the whole calculation. Replicas in the same availability zone, using the same software version and configuration, fed the same bad input, or sharing one power supply fail **together**. Correlated failures are why real-world redundancy delivers much less than the formula promises. Cloud region outages, bad configuration pushes (Book 08) and leap-second bugs hit all replicas at once. Design for independence explicitly, with different zones, staggered rollouts and diverse implementations, and do not assume it.

### Retries

If each attempt fails independently with probability 0.1, three attempts all fail with probability 0.1³ = 0.001. Retries turn a 10% failure rate into 0.1%, but only for **transient, independent** failures such as a dropped packet or a busy replica.

When failures are caused by **overload**, they are not independent. Every client retrying multiplies load:

- 3 retries at each of 3 layers can produce 4³ = 64 attempts at the bottom layer for one user request.
- The resulting **retry storm** keeps the system overloaded long after the original trigger.

This is why retries need exponential backoff with jitter, retry budgets (for example, retries at most 10% of requests), and retrying at only one layer (Books 06 and 22).

## Expected value

The **expected value** is the probability-weighted average outcome: E[X] = Σ x · P(X = x). Expectation is **linear**: E[X + Y] = E[X] + E[Y], even for dependent variables. This makes many calculations easy.

- **Cost of a cache**: with a hit rate h, a hit cost of 1 ms and a miss cost of 50 ms, the expected latency is h·1 + (1 − h)·50. At 90% hits it is 5.9 ms, and at 99% it is 1.49 ms. Going from a 90% to a 99% hit rate cuts average latency by 4×, because misses dominate.
- **Expected attempts until success** with success probability p is 1/p (geometric distribution). If a lock acquisition succeeds 25% of the time under contention, expect 4 attempts.
- **Coupon collector**: drawing uniformly at random from n items, the expected number of draws to see all of them is n·(1 + 1/2 + … + 1/n) ≈ n ln n. For n = 100 it is 518.7 draws. This is why random sampling takes a long time to cover everything: random load balancing to reach every backend, random testing to hit every branch, or sampled traces that need to include every endpoint.

## The birthday problem and ID collisions

With n items assigned uniformly at random among N values, the probability that at least two share a value is:

```text
P(collision) = 1 − (N/N)·((N−1)/N)·…·((N−n+1)/N)  ≈  1 − e^(−n²/2N)
```

Values computed for this book:

| Scenario | Result |
|---|---|
| 23 people, 365 birthdays | P(shared birthday) = **50.7%** |
| 70 people | **99.9%** |
| Random 32-bit IDs: n for 50% collision chance | **≈ 77,163** items |
| Random UUIDv4 (122 random bits): n for 50% chance | **≈ 2.7 × 10¹⁸** |
| 1 billion UUIDv4s: P(any collision) | **≈ 9.4 × 10⁻²⁰** |

The rule of thumb: collisions become likely around **√N** items, not around N. A 32-bit random ID space has 4.3 billion values, but collisions become likely after only about 77,000 IDs. Practical consequences:

- **Never use random 32-bit IDs** for anything at scale. Use 64-bit IDs from a coordinated generator (snowflake-style), or 128-bit random UUIDs (v4) or time-ordered UUIDs (v7).
- **Short URL codes**: 7 characters of base62 give 62⁷ ≈ 3.5 × 10¹² values, so random codes start colliding after about 2 million links. Check for collisions and retry, or derive codes from a sequence.
- **Hash-based deduplication**: 64-bit hashes are fine for millions of items but risky at billions (√2⁶⁴ ≈ 4 × 10⁹). Content addressing such as git and container image digests uses 256-bit hashes (SHA-256), where accidental collisions are effectively impossible.
- The same mathematics governs **birthday attacks** on cryptographic hashes. Finding any collision takes about 2^(bits/2) work, which is why 128-bit hashes such as MD5 give at most 64-bit collision resistance, and MD5's structural weaknesses make collisions practical today.

## Bayes' theorem and base rates

```text
P(A | B) = P(B | A) · P(A) / P(B)
```

The most important practical lesson of Bayes' theorem is that **rare events produce mostly false alarms, even with accurate detectors**.

A fraud model flags 95% of fraudulent transactions (the true positive rate) and wrongly flags 1% of legitimate ones (the false positive rate). Fraud is 0.1% of transactions. What fraction of flagged transactions are fraud?

```text
P(fraud | flagged) = 0.95 × 0.001 / (0.95 × 0.001 + 0.01 × 0.999) = 0.00095 / 0.010940 ≈ 8.7%
```

Over 91% of flags are false positives. The same calculation for a medical test that is 99% sensitive and 95% specific, applied to a condition with 1% prevalence, gives **16.7%**. A positive result is still probably wrong.

Engineering consequences:

- **Alerting**: an alert on a rare condition with a modest false-positive rate pages people mostly for nothing, and alert fatigue follows. Alert on symptoms with high precision, such as SLO burn rates (Book 08), or require several signals.
- **Security detection**: intrusion detection systems with low false-positive rates still drown analysts on high-volume traffic.
- **ML evaluation**: report precision and recall at the real base rate, not "accuracy". A model that always predicts "not fraud" is 99.9% accurate (Book 31).

**Naive Bayes classifiers** (classic spam filters) apply Bayes' theorem to word occurrences, assuming words are independent given the class. The assumption is false, and the classifiers still work surprisingly well.

## Distributions you will meet

| Distribution | Models | Example |
|---|---|---|
| **Bernoulli / binomial** | Successes in n independent yes/no trials | Conversions among n visitors; failed requests among n |
| **Geometric** | Trials until first success | Retries until success; mean 1/p |
| **Poisson** | Count of independent events in an interval with rate λ | Requests per second; mean = variance = λ |
| **Exponential** | Time between Poisson events; memoryless | Inter-arrival times; time to next failure for constant-rate failures |
| **Uniform** | Equal likelihood over a range | Random jitter; hash outputs (ideally) |
| **Normal (Gaussian)** | Sums of many small independent effects | Measurement noise; averages of many samples (central limit theorem) |
| **Log-normal** | Products of many positive factors | **Latencies**, file sizes, session lengths — long right tails |
| **Power law / Zipf** | Rank-frequency with heavy tails | Key popularity (hot keys), word frequencies, followers, city sizes |

Two engineering facts follow from the last two rows:

1. **Latencies are not normally distributed.** They have long tails, so means and standard deviations describe them poorly. Use percentiles (Chapter 3).
2. **Access patterns follow Zipf-like distributions.** A small fraction of keys gets most requests. That makes caching effective (Book 06), and it also creates hot partitions and skew (Books 22 and 28).

### Memorylessness and its traps

For an exponential distribution, the time remaining until the next event does not depend on how long you have already waited. Hardware failure models often assume a constant failure rate, which gives exponentially distributed lifetimes and the "MTBF" figure. Real disks follow a **bathtub curve**: high infant mortality, a stable period, then wear-out. Backblaze's public drive statistics show annual failure rates varying several-fold by model and age. With 1,000 drives at a 1.5% annual failure rate, expect about 15 failures per year, or more than one per month. Fleet-scale systems therefore treat failure as routine.

## Randomized algorithms

Randomness is a design tool:

- **Random load balancing and power of two choices**: picking the less-loaded of two random servers reduces the maximum load dramatically compared with one random choice. With n balls in n bins, the maximum bin load drops from about log n / log log n to about log log n (Mitzenmacher). Envoy and NGINX implement this as "P2C" or "random two".
- **Jitter**: randomizing retry delays and cache expiry times desynchronizes clients and prevents thundering herds.
- **Sampling**: estimating a metric from a random sample has error that shrinks with √n (Chapter 3), so 10,000 samples estimate a proportion to within about ±1%.
- **Probabilistic data structures**: Bloom filters, HyperLogLog and Count-Min sketches trade a quantified error for large memory savings (Book 20, Chapter 8).
- **Randomized algorithms**: quicksort with random pivots (expected O(n log n) on any input), Monte Carlo estimation, randomized primality tests used in cryptography (Chapter 6).

!!! summary "Chapter summary"
    - Count with product and sum rules, permutations and combinations; use counts for security (OTP and password search spaces) and for complexity (2ⁿ explosion); pigeonhole makes hash collisions inevitable.
    - Use complements, independence and conditional probability; series dependencies multiply availability (0.999⁴ = 99.6%), redundancy multiplies failure probabilities — but only for independent failures, which real systems rarely have.
    - Retries help for independent transient failures and harm under overload (multiplying attempts); use backoff, jitter and retry budgets.
    - Expected value is linear; cache hit rate dominates average latency; geometric waits average 1/p; coupon collector needs ≈ n ln n draws.
    - Collisions appear around √N items (23 birthdays → 50.7%; 32-bit random IDs → ~77,000; UUIDv4 → 2.7 × 10¹⁸).
    - Bayes' theorem: rare events make most alarms false (fraud flags 8.7% precise); latencies are log-normal and access is Zipf-like; randomness (P2C, jitter, sampling, sketches) is a powerful design tool.

!!! exercise "Exercises"
    1. Compute the collision probability for your system's ID scheme at its expected ten-year volume.
    2. Model the availability of one of your request paths with its real dependencies, then list which failures are correlated.
    3. Simulate retries with three layers and three retries each under an overload where failures persist; count the bottom-layer attempts per user request.
    4. Compute the precision of one of your alerts from its base rate and false-positive rate, and decide whether it should page.
    5. Simulate random vs power-of-two-choices load balancing for 1,000 servers and 1,000,000 requests and compare maximum loads.
