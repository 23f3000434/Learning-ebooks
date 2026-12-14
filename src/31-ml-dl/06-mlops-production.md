# MLOps: Deploying, Monitoring and Governing Models in Production

## The problem

A model that scored well in a notebook goes to production. Two months later its precision has halved. Fraudsters adapted, a partner changed an input field's format, and the feature computed in the serving path differs slightly from the training version. Nobody noticed, because nobody monitored the model's inputs or outcomes. Google's paper "Hidden Technical Debt in Machine Learning Systems" (Sculley et al., 2015) observed that the model code is a small part of a real ML system. Data pipelines, feature management, serving, monitoring and retraining dominate, and they are engineering problems.

## First principle: a production model is a software component whose behaviour depends on data, so its training data, features, code and parameters must be versioned together, its inputs and outputs monitored continuously, and its retraining and rollout automated with the same safeguards as any deployment

## The ML lifecycle

```text
problem framing → data collection & labelling → feature engineering → training & tuning
     ↑                                                                       ↓
monitoring & feedback ← deployment (shadow → canary → full) ← evaluation & approval
```

**MLOps** applies DevOps practices to this loop: version control, CI/CD, testing, monitoring and automation (Book 08). It also adds data and model versioning, experiment tracking and drift monitoring.

## Reproducibility and tracking

Every model in production should be traceable to:

- the **training data snapshot**: an Iceberg or Delta table version, a dataset hash, or DVC/lakeFS references (Book 28);
- the **feature definitions and code**, as a git commit;
- **hyperparameters, random seeds and environment**: container image, library versions, hardware;
- **evaluation results** on the agreed test sets and slices.

**Experiment tracking** tools such as MLflow, Weights & Biases and Neptune record runs, parameters, metrics and artefacts. A **model registry** (MLflow Model Registry, SageMaker, Vertex AI) stores versioned models with their lineage, stage (staging, production, archived), approval status and **model cards**. A model card documents intended use, training data, performance by slice, limitations and ethical considerations.

```python
import mlflow

with mlflow.start_run(run_name="fraud-lgbm-2026-03"):
    mlflow.log_params({"num_leaves": 63, "learning_rate": 0.03, "train_snapshot": "orders@v8812"})
    model.fit(X_train, y_train, eval_set=[(X_valid, y_valid)])
    mlflow.log_metrics({"val_pr_auc": pr_auc, "val_recall_at_p80": recall_at_p80})
    mlflow.lightgbm.log_model(model, "model", registered_model_name="fraud-detector")
```

## Training–serving consistency

**Training–serving skew** happens when features are computed differently in training (batch SQL or pandas over historical data) and in serving (application code over live requests). Examples:

- a different time-zone handling;
- a window of "last 30 days" against "last 30 calendar days";
- missing values filled differently;
- a lookup table that changed.

Remedies:

- **Feature stores** (Book 28, Chapter 6). Features are defined once, computed point-in-time for training, and served from the same definitions online.
- **One preprocessing code path**: package transformations with the model (scikit-learn pipelines, exported preprocessing graphs).
- **Log the features at serving time** and use the logs for the next training run ("log and wait"). Training data then matches exactly what the model saw.
- **Compare distributions** of training features and live features as part of monitoring.

## Serving patterns

| Pattern | Use | Notes |
|---|---|---|
| **Batch scoring** | Daily churn scores, recommendations precomputed overnight | Simple, cheap; results written to a table or cache |
| **Online (real-time) inference** | Fraud checks during payment, ranking per request | Latency budgets (often < 50 ms); features from online store |
| **Streaming inference** | Scoring events as they flow through Kafka/Flink | Near-real-time without request coupling |
| **On-device / edge** | Keyboards, camera effects, offline apps | Small quantized models (Core ML, TFLite/LiteRT, ONNX Runtime Mobile); privacy |
| **LLM APIs and self-hosted LLMs** | Generative features | Book 10; serving engines from Chapter 5 |

Implementation options for online serving:

- package the model in the service itself (a LightGBM model in a Python or Java service; ONNX Runtime for portable, fast inference);
- use a dedicated model server: NVIDIA Triton, TorchServe, KServe on Kubernetes, BentoML, Ray Serve;
- use managed endpoints: SageMaker, Vertex AI, Azure ML.

Optimize with batching, quantization, compiled runtimes (ONNX Runtime, TensorRT) and caching for repeated inputs.

**Fallbacks** are essential. If the model service times out or fails, the product must still work, with a rule-based default, the previous model, or a safe decision such as "send to manual review". Combine them with timeouts and circuit breakers (Book 06).

## Safe rollout

Model changes are deployments, and they are riskier than code changes because their failures are statistical rather than crashes:

1. **Offline gates**: the new model must beat the current one on agreed metrics and slices, with no regressions in critical segments or in fairness metrics.
2. **Shadow deployment**: score live traffic without acting on the scores, and compare distributions and disagreements with the current model.
3. **Canary or A/B test** with business metrics and guardrails (Chapter 3).
4. **Gradual ramp-up** with automated rollback triggers.
5. **Keep the previous model deployable** for instant rollback.

## Monitoring

Monitor at four levels:

| Level | Signals |
|---|---|
| **Service health** | Latency percentiles, errors, throughput, resource use (Book 07) |
| **Data quality** | Missing values, schema violations, out-of-range values, unseen categories in inputs |
| **Drift** | Changes in input feature distributions (data drift) and in prediction distribution |
| **Outcomes** | Model performance against actual labels when they arrive; business KPIs |

Kinds of drift:

- **Data drift (covariate shift)**: the input distribution changes. Examples are a new customer segment, a marketing campaign, or a new app version that sends different values.
- **Concept drift**: the relationship between inputs and outcomes changes. Fraudsters adapt, customer preferences shift, the economy changes.
- **Label drift**: the base rate changes, which affects precision and calibration (Book 30, Chapter 2).

Measure drift with distribution comparisons: the population stability index (PSI), Kolmogorov–Smirnov tests, Jensen–Shannon divergence, or tests on summary statistics. Use them per feature, prioritized by feature importance. Tools: Evidently, WhyLabs, Arize, Fiddler, or custom jobs over the logged features.

**Label delay** complicates outcome monitoring. Fraud chargebacks arrive weeks later, and loan defaults months later. Use leading indicators in the meantime: drift, prediction distributions, and the agreement rate of manual reviews with the model.

## Retraining

| Strategy | When |
|---|---|
| Scheduled (weekly, monthly) | Stable domains with gradual drift |
| Triggered by drift or performance drops | Volatile domains |
| Continuous / online learning | Very fast-changing domains (ads, some recommendations); higher risk, needs strong safeguards |

Automate the pipeline end to end: data extraction with point-in-time features, training, evaluation against the current production model, registration, and rollout through the same gates. Kubeflow Pipelines, Vertex Pipelines, SageMaker Pipelines, Airflow or Dagster can orchestrate it. Human approval remains common for high-stakes models.

Watch for **feedback loops**:

- A fraud model that blocks transactions never sees whether they were fraudulent.
- A recommender trains on clicks on items it chose to show.

Keep random exploration or holdout traffic to get unbiased labels.

## Responsible ML

Models affect people, so production ML must address the following.

- **Fairness**: measure performance and error rates across groups, including protected attributes where lawful and appropriate. A model can be accurate overall and much worse for some groups, or encode historical discrimination present in its labels, as in hiring and lending. Fairness definitions such as equal opportunity, demographic parity and calibration within groups can conflict, so choose deliberately, document the choice, and involve domain and legal experts.
- **Explainability**: give reason codes for individual decisions where people are affected (Chapter 2), and use model cards and documentation.
- **Privacy**: minimize personal data in training and features, control access to training data, and consider differential privacy for sensitive aggregates. Models can memorize and leak training data, especially LLMs fine-tuned on raw records. Comply with DPDP and GDPR (Book 28, Chapter 6).
- **Security**: adversarial inputs, data poisoning of training pipelines, model theft through APIs, and for LLM systems prompt injection and data exfiltration through tools (Books 09 and 11).
- **Regulation**: the **EU AI Act**, in force since August 2024 and phasing in obligations through 2026–2027, classifies AI systems by risk. High-risk uses such as credit scoring, hiring, education and critical infrastructure must meet requirements for risk management, data governance, documentation, human oversight, accuracy and robustness. General-purpose AI model providers have their own obligations. Sector regulators, such as the RBI for lending in India and bank model-risk guidance like the US SR 11-7, expect model validation and monitoring.

## The ML engineer's checklist

Before launch:

- [ ] Problem framed with a decision, a label definition, point-in-time features and a baseline (Chapter 1).
- [ ] No leakage; time and group splits; slices evaluated; calibration checked (Chapters 2–3).
- [ ] Data, code and parameters versioned; model registered with a model card.
- [ ] Training–serving consistency verified on logged live features.
- [ ] Latency and cost within budget; fallback behaviour defined.
- [ ] Shadow and canary plan with business metrics, guardrails and rollback.
- [ ] Monitoring for service health, data quality, drift and outcomes, with owners and alerts.
- [ ] Retraining plan, feedback-loop mitigation and responsible-AI review.

!!! summary "Chapter summary"
    - Most of a production ML system is data, features, serving, monitoring and automation; MLOps applies DevOps with data and model versioning.
    - Track experiments and register models with data snapshots, code commits, parameters, environments, slice metrics and model cards.
    - Prevent training–serving skew with feature stores, shared preprocessing and serving-time feature logging.
    - Serve in batch, online, streaming or on-device modes with model servers or embedded runtimes, always with fallbacks; roll out through offline gates, shadow, canary and gradual ramps with rollback.
    - Monitor service health, data quality, data/concept/label drift (PSI, KS) and outcomes despite label delays; retrain on schedules or triggers with automated pipelines while countering feedback loops.
    - Address fairness, explainability, privacy, security and regulation (EU AI Act, sector model-risk rules) as part of engineering.

!!! summary "Book 31 summary"
    You can now frame ML problems around decisions with leakage-free labels and features; build and compare linear models, decision trees, random forests and gradient boosting with sound splits, feature engineering and interpretation; evaluate with the right metrics for imbalance, ranking, regression and forecasting, choose thresholds by cost, and calibrate probabilities; train and debug neural networks in PyTorch and understand CNNs, RNNs, embeddings, generative models and training at scale; explain transformers, LLM pre-training, post-training, fine-tuning and the memory-bound mechanics of inference; and run models in production with versioning, consistent features, safe rollouts, drift monitoring, retraining and responsible-AI practices. Next: **Book 32 — Kubernetes, Cloud Architecture and Site Reliability Engineering**.

!!! exercise "Exercises"
    1. Track three training runs of a model with MLflow and register the best one with a model card that includes slice metrics.
    2. Serve a gradient-boosted model behind a FastAPI or Java endpoint with ONNX Runtime, a 30 ms timeout and a rule-based fallback; load-test it.
    3. Log serving features for a week (or simulate it) and compute PSI against the training distribution for the top five features.
    4. Simulate concept drift in a synthetic dataset, detect it with a monitoring job, and trigger an automated retraining pipeline.
    5. Evaluate a credit or hiring model on a public dataset for error-rate differences across groups and document the trade-offs between two fairness definitions.
