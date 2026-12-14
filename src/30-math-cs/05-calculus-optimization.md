# Calculus, Logarithms and Optimization

## The problem

Why does binary search on a billion items need only 30 steps? Why does a learning rate that is too high make model training diverge? How do neural networks compute gradients for billions of parameters? Why does compound growth in traffic surprise capacity planners? Calculus and its relatives — exponentials, logarithms, rates of change and optimization — explain growth, sensitivity and learning. Engineers need intuition and computational fluency here more than symbolic manipulation.

## First principle: derivatives measure how fast an output changes when an input changes; optimization follows derivatives downhill to find good parameters; and exponentials and logarithms describe repeated multiplication — growth, halving and information

## Exponentials and logarithms

**Exponential growth**: a quantity multiplied by a constant factor in each period, y = y₀ · (1 + r)ᵗ.

- Traffic growing 10% per month grows 1.1¹² ≈ 3.14× in a year. A capacity plan sized for "a bit more than now" fails within months.
- The **doubling time** is ≈ 70 / (percentage growth per period). At 10% per month, traffic doubles in about 7 months.
- Exponential backoff waits 1 s, 2 s, 4 s, 8 s, …, base·2ⁿ, usually capped at a maximum and randomized with jitter.

A **logarithm** is the inverse of exponentiation: log_b(x) is the power to which b must be raised to get x. In computing, base 2 dominates:

| Quantity | Value | Meaning |
|---|---|---|
| log₂(1,000,000) | 19.93 | Binary search over a million items takes ≤ 20 comparisons |
| log₂(1,000,000,000) | 29.90 | A billion items: ≤ 30 comparisons; a balanced tree of a billion keys has height ≈ 30 |
| log₂(n) bits | — | Bits needed to represent n distinct values (e.g. 2³² ≈ 4.3 billion IPv4 addresses) |

Logarithms explain why O(log n) algorithms scale so well: multiplying the data by 1,000 adds only about 10 steps. B-trees with a fanout of several hundred reach billions of rows in 3–4 levels (Book 21), because the logarithm's base is the fanout: log₅₀₀(10⁹) ≈ 3.3.

Useful identities:

- log(ab) = log a + log b. Products become sums, which is why ML works with log-probabilities: multiplying many small probabilities underflows, while adding their logs does not.
- log_b(x) = ln(x)/ln(b).
- e^(ln x) = x.

**Log scales** in charts make exponential trends straight lines, and make values spanning orders of magnitude readable, for example latency from 1 ms to 10 s. Use them for latency histograms, growth charts and error rates.

## Derivatives

The **derivative** f′(x) is the instantaneous rate of change of f at x: the slope of the tangent line, defined as the limit of [f(x + h) − f(x)] / h as h → 0.

| Function | Derivative |
|---|---|
| c (constant) | 0 |
| xⁿ | n·xⁿ⁻¹ |
| eˣ | eˣ |
| ln x | 1/x |
| sum f + g | f′ + g′ |
| product f·g | f′g + fg′ |
| **chain rule** f(g(x)) | f′(g(x)) · g′(x) |

Engineering uses of rates of change:

- **Monitoring**: Prometheus's `rate()` computes per-second derivatives of counters. Alerting on the **rate of change** of a metric, such as disk usage growth, predicts exhaustion: `predict_linear(node_filesystem_avail_bytes[6h], 4*3600) < 0` fires if the disk will fill within 4 hours at the current trend.
- **Sensitivity analysis**: how much does p99 latency change per 1% increase in cache miss rate? The derivative of the queueing formula (Chapter 3) shows why systems near saturation are extremely sensitive. d/dρ [S/(1 − ρ)] = S/(1 − ρ)², which grows without bound as ρ approaches 1.
- **Control systems**: autoscalers and TCP congestion control react to rates of change and errors (proportional–integral–derivative ideas). Reacting too strongly causes oscillation, known as "flapping" in autoscaling.

### Partial derivatives and gradients

For a function of many variables, f(w₁, …, wₙ), the **partial derivative** ∂f/∂wᵢ is the rate of change in one variable with the others held fixed. The **gradient** ∇f = (∂f/∂w₁, …, ∂f/∂wₙ) points in the direction of steepest increase.

## Optimization and gradient descent

Training a machine-learning model means finding parameters w that minimize a **loss function** L(w), which measures error on the training data. **Gradient descent** repeatedly steps opposite the gradient:

```text
w ← w − η · ∇L(w)        η = learning rate
```

Minimizing f(x) = (x − 3)², whose derivative is f′(x) = 2(x − 3), starting from x = 0 with η = 0.1:

| Step | x |
|---|---|
| 1 | 0.6 |
| 2 | 1.08 |
| 3 | 1.464 |
| 4 | 1.7712 |
| 5 | 2.017 |

Each step moves 20% of the remaining distance toward the minimum at 3. The **learning rate** controls this. Too small, and convergence takes forever. Too large (here, η > 1), and each step overshoots by more than the previous error, so x oscillates and diverges. Training curves where the loss goes to NaN or explodes are usually caused by a learning rate that is too high, sometimes by numerical overflow.

Variants used in practice:

- **Stochastic and mini-batch gradient descent** estimate the gradient from a small random batch of training examples instead of the whole dataset. That is far cheaper per step, and the noise helps escape poor regions.
- **Momentum** accumulates a velocity across steps.
- **Adam** and **AdamW** adapt the learning rate per parameter from running averages of gradients and squared gradients. AdamW is the default optimizer for transformers.
- **Learning-rate schedules**: a warm-up from a small rate, then cosine or linear decay.

Losses for neural networks are not convex, so they have many local minima and saddle points. In very high dimensions, these optimizers nevertheless find parameters that generalize well, a result that is still being studied.

### Backpropagation: the chain rule at scale

A neural network is a composition of functions: layers. The chain rule gives the derivative of the loss with respect to every parameter, computed efficiently **backwards** from the output. Each layer multiplies the gradient flowing in by its local derivative. This is **reverse-mode automatic differentiation**. It computes all n partial derivatives in roughly the cost of one or two forward passes, regardless of n. That is what makes training models with billions of parameters possible.

```python
import torch

w = torch.tensor([0.5, -1.0], requires_grad=True)
x = torch.tensor([2.0, 3.0])
y_true = torch.tensor(1.0)

y_pred = torch.sigmoid(w @ x)              # forward: dot product, then sigmoid
loss = (y_pred - y_true) ** 2
loss.backward()                            # reverse-mode autodiff via the chain rule
print(w.grad)                              # ∂loss/∂w for each weight
```

Frameworks (PyTorch, JAX, TensorFlow) build a computation graph during the forward pass and apply the chain rule backwards. The chain rule also explains **vanishing and exploding gradients**. Multiplying many derivatives smaller than 1 shrinks the gradient toward zero, and multiplying many larger than 1 makes it explode. Residual connections, normalization layers, careful initialization and gradient clipping are the remedies (Book 31).

### Other optimization in engineering

Not all optimization is gradient-based:

- **Convex optimization** has a single global minimum and efficient solvers. Examples are linear regression, logistic regression and portfolio problems.
- **Linear and integer programming** handle resource allocation, scheduling, routing and capacity under constraints (OR-Tools, Gurobi, HiGHS). Kubernetes scheduling and cloud bin packing are related problems.
- **Black-box optimization** suits expensive functions without gradients. Hyperparameter tuning uses Bayesian optimization (Optuna), and so does tuning configuration parameters such as database knobs (OtterTune) and JVM flags.
- **Binary search over a monotonic parameter** is the simplest optimizer. Examples: finding the maximum throughput a service sustains under an SLO, or the earliest bad commit (`git bisect`).

## Integrals and areas, briefly

The **integral** accumulates quantities: the area under a curve. In engineering it appears as:

- **total from a rate**: integrating requests per second over time gives total requests; integrating power gives energy;
- **probability from a density**: the probability that a latency is below t is the area under its density up to t (the cumulative distribution function, CDF), and percentiles invert the CDF (Chapter 3);
- **expected values of continuous variables**: E[X] = ∫ x f(x) dx;
- **error budgets**: the integral of the error rate over the SLO window equals the budget consumed (Book 08).

Numerical integration (summing small slices) is how computers do all of this. Prometheus's `increase()` is a discrete integral of a rate.

## Asymptotics as calculus

Big-O notation (Book 20) is about how functions grow as n → ∞, which is a limit statement. Comparing growth rates is calculus on functions: n log n grows faster than n but slower than n^1.01 for large enough n, and every polynomial is eventually dominated by any exponential. In practice:

- Constants matter at real sizes. An O(n log n) algorithm with a large constant can lose to an O(n²) one for n < 50, which is why sort implementations switch to insertion sort for small arrays.
- **Amortized analysis** sums costs over a sequence. A dynamic array that doubles its capacity performs n appends with total copying of 1 + 2 + 4 + … + n < 2n element moves, so each append costs O(1) on average.

!!! summary "Chapter summary"
    - Exponential growth compounds (10%/month ≈ 3.14×/year; doubling time ≈ 70/r%); exponential backoff doubles waits; logarithms invert exponentials: log₂(10⁹) ≈ 30 steps for binary search; log-probabilities avoid underflow; log scales show wide ranges.
    - Derivatives measure rates of change: Prometheus `rate()` and `predict_linear`, sensitivity near saturation (S/(1 − ρ)²), control loops and flapping; gradients point uphill in many dimensions.
    - Gradient descent steps against the gradient; the learning rate trades speed against divergence (worked example converging toward 3); SGD, momentum, Adam/AdamW and schedules are standard.
    - Backpropagation is the chain rule applied in reverse (reverse-mode autodiff), computing all gradients in about one pass; it explains vanishing and exploding gradients.
    - Convex, linear/integer, black-box and binary-search optimization solve engineering problems without gradients; integrals turn rates into totals and densities into probabilities; asymptotics and amortization are limit reasoning.

!!! exercise "Exercises"
    1. Project a service's traffic 18 months ahead from its monthly growth rate and compute when current capacity will be exceeded.
    2. Write a Prometheus alert using `predict_linear` that fires four hours before a disk fills, and test it with a synthetic fill.
    3. Implement gradient descent for linear regression in NumPy; plot loss against iterations for learning rates 0.001, 0.01, 0.1 and 1.0.
    4. Use PyTorch autograd to compute the gradient of a two-layer network's loss and verify one component numerically with finite differences.
    5. Use binary search with a load generator to find the maximum requests per second a service sustains with p99 < 200 ms.
