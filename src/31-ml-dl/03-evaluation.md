# Evaluating Models: Metrics, Imbalance, Calibration and Online Testing

## The problem

A fraud model reports 99% accuracy. It catches none of the fraud. A credit model's probabilities say 10% risk, but 25% of those customers default. A recommender improves offline NDCG by 4% and lowers revenue when launched. Evaluation decides whether a model is any good. The wrong metric, an unrepresentative test set or ignoring calibration leads teams to ship harmful models with confidence.

## First principle: evaluate a model with metrics that reflect the decision it supports and the costs of each kind of error, on data that represents production, and confirm offline gains with online experiments

## Classification metrics

For a binary classifier with a decision threshold, every prediction falls in one cell of the **confusion matrix**:

|  | Predicted positive | Predicted negative |
|---|---|---|
| **Actually positive** | True positive (TP) | False negative (FN) |
| **Actually negative** | False positive (FP) | True negative (TN) |

| Metric | Formula | Question it answers |
|---|---|---|
| Accuracy | (TP + TN) / all | Fraction correct — misleading with imbalance |
| **Precision** | TP / (TP + FP) | Of flagged items, how many are real? (cost of false alarms) |
| **Recall** (sensitivity, TPR) | TP / (TP + FN) | Of real positives, how many did we catch? (cost of misses) |
| Specificity | TN / (TN + FP) | Of negatives, how many did we leave alone? |
| False positive rate | FP / (FP + TN) | Fraction of negatives wrongly flagged |
| F1 | 2·P·R / (P + R) | Harmonic mean of precision and recall |

### Imbalance in practice

A synthetic dataset of 100,000 transactions with **1.1% positives**, a gradient-boosted classifier, and a held-out test set of 30,000 rows, run for this book:

| Predictor | Accuracy | Precision | Recall | F1 |
|---|---|---|---|---|
| Always predict "not fraud" | **0.9889** | — | 0.000 | 0 |
| Model, threshold 0.5 | 0.9923 | 0.734 | 0.480 | 0.581 |
| Model, threshold 0.2 | 0.9918 | 0.648 | 0.565 | 0.604 |
| Model, threshold 0.05 | 0.9851 | 0.399 | 0.679 | 0.502 |

ROC AUC = 0.936; PR AUC (average precision) = 0.599.

Observations:

- The useless constant predictor has 98.9% accuracy. **Never report accuracy alone on imbalanced problems.**
- **The threshold is a business decision.** Lowering it catches more fraud (recall 0.48 → 0.68) at the cost of more false alarms (precision 0.73 → 0.40). The right point depends on the cost of a missed fraud compared with the cost of a manual review or a blocked legitimate customer.
- ROC AUC (0.936) looks excellent, while **PR AUC** (0.599) shows that it is hard to achieve high precision at useful recall. With rare positives, the precision–recall curve is more informative than the ROC curve, because the ROC's false positive rate is diluted by the huge number of negatives.

### Choosing a threshold by cost

Choose the threshold that minimizes expected cost on validation data. For example:

- a missed fraud costs ₹8,000 on average (the chargeback plus fees);
- a manual review costs ₹60;
- a wrongly declined good customer costs ₹400 in lost margin and goodwill.

Compute the total cost at each threshold and pick the minimum. Another way to frame it is to set the threshold by **capacity**: "the review team can handle 500 cases per day", so flag the 500 highest-scoring transactions. Then the relevant metric is **precision at k**.

### Handling imbalance

- Use appropriate metrics (PR AUC, recall at a fixed precision, precision at k) and thresholds, rather than resampling by reflex.
- **Class weights** in the loss (`class_weight="balanced"`, `scale_pos_weight` in XGBoost) make errors on rare positives cost more.
- **Resampling**: undersampling the majority class speeds up training. Oversampling or SMOTE rarely beats class weights with gradient boosting, and it distorts probabilities. If you resample, recalibrate afterwards.
- Get **more positive labels**: from investigations, by relabelling or with active learning.

## Ranking and retrieval metrics

For search, recommendations and RAG retrieval (Book 10):

| Metric | Meaning |
|---|---|
| Precision@k / Recall@k | Fraction of the top k that is relevant; fraction of all relevant items found in top k |
| MRR (mean reciprocal rank) | Average of 1/rank of the first relevant result |
| **NDCG@k** | Rewards relevant items more when ranked higher, with graded relevance; normalized to [0, 1] |
| MAP | Mean average precision across queries |
| Hit rate@k | Fraction of queries with at least one relevant item in top k |

## Regression and forecasting metrics

- **MAE** is robust and interpretable in units ("off by 4.2 minutes on average").
- **RMSE** penalizes large errors more.
- **MAPE** and **sMAPE** give percentage errors. They break near zero and are asymmetric.
- **Quantile (pinball) loss** evaluates prediction intervals. For example, a p90 delivery-time estimate should be exceeded only 10% of the time.
- Always compare against **naive baselines**: the last value, the same period last week, the moving average. Many forecasting models fail to beat seasonal naive baselines.
- For forecasts, evaluate with **rolling-origin backtesting**: train up to time t, forecast t + 1…t + h, move t forward, and repeat.

## Calibration

A model is **calibrated** if, among cases it scores at 0.3, about 30% are actually positive. Calibration matters whenever probabilities are used as probabilities:

- expected-cost decisions;
- pricing risk;
- combining models;
- showing likelihoods to users ("80% chance of arriving on time").

- **Reliability diagrams** plot predicted probability (binned) against observed frequency. A calibrated model lies on the diagonal.
- **Brier score** (mean squared error of probabilities) and **expected calibration error** summarize calibration.
- Logistic regression is often well calibrated. Boosted trees, random forests, resampled training and neural networks often are not.
- **Fix** calibration with Platt scaling (a logistic fit on scores) or isotonic regression, fitted on held-out data (`CalibratedClassifierCV`). Calibration does not change the ranking, so AUC is unchanged.

Discrimination (ranking positives above negatives, measured by AUC) and calibration (probabilities that mean what they say) are different properties. A model can be strong in one and weak in the other.

## Representative evaluation data

Offline metrics are only as good as the test data:

- **Distribution match**: the test data should reflect production traffic: recent periods, all regions and platforms, the real class balance.
- **Slices**: report metrics per segment: new vs returning users, regions, device types, languages, and protected attributes where lawful and appropriate. A model can improve overall while getting worse for a group (Book 29, Chapter 6).
- **Label quality**: noisy or biased labels cap measurable performance and can mislead. Audit a sample of labels. Fraud labels, for example, exist only for transactions that were investigated.
- **Selection bias from the current system**: you observe outcomes only for actions taken. Loans denied by the old model have no repayment labels, and recommendations never shown have no clicks. Counterfactual methods (inverse propensity weighting) and exploration traffic address this.

## Online evaluation

Offline improvements must be confirmed in production:

1. **Shadow mode**: the new model scores live traffic without affecting decisions. Compare its outputs, latency and errors with the current model.
2. **Canary or A/B test**: route a fraction of traffic to the new model and compare **business metrics** (fraud losses, conversion, revenue, user retention) with guardrails, using the statistical care from Book 29, Chapter 6.
3. **Interleaving** for ranking: mix results from two rankers in one list and see which ranker's items users choose. It is far more sensitive than A/B tests for ranking changes.
4. **Long-term holdouts** detect slow effects, such as recommendation diversity collapsing or fraudsters adapting.

Offline–online gaps are common. They come from leakage, distribution shift, feedback effects, latency changing user behaviour, or offline metrics that do not reflect business value. Track the relationship between the offline metric and the online impact across launches, to learn how much to trust offline gains.

## Evaluating LLM-based systems

Generative systems need additional methods (Book 10, Chapter 8, and Book 11):

- task-specific test sets with reference answers;
- rubric-based grading by humans or LLM judges calibrated against human labels;
- pairwise comparisons;
- retrieval metrics for RAG;
- safety and refusal tests;
- online feedback signals.

Everything in this chapter still applies: representative data, slices, cost-aware decisions and online confirmation.

!!! summary "Chapter summary"
    - Use the confusion matrix and precision, recall, specificity, FPR and F1; accuracy misleads under imbalance (a constant predictor scored 98.9% while catching nothing).
    - The threshold is a business decision: choose by expected cost or review capacity; PR AUC (0.60) reveals difficulty that ROC AUC (0.94) hides for rare positives; prefer class weights and good metrics to blind resampling.
    - Ranking metrics (precision/recall@k, MRR, NDCG, MAP) and regression/forecast metrics (MAE, RMSE, quantile loss, backtesting against naive baselines) fit other tasks.
    - Calibration makes probabilities trustworthy; check reliability diagrams and Brier scores; fix with Platt or isotonic scaling.
    - Test data must match production, be sliced by segment, have audited labels, and account for selection bias.
    - Confirm offline gains with shadow mode, A/B tests, interleaving and holdouts; LLM systems add rubric, pairwise and safety evaluation.

!!! exercise "Exercises"
    1. Reproduce the imbalanced-classification experiment and plot precision and recall against the threshold.
    2. Define error costs for a fraud or churn scenario and select the cost-minimizing threshold on validation data.
    3. Plot a reliability diagram for a gradient-boosted model, calibrate it with isotonic regression, and compare Brier scores before and after.
    4. Evaluate a model on five data slices and find the slice where it performs worst; propose a fix.
    5. Build a rolling-origin backtest for a demand forecast and compare a gradient-boosted model with a seasonal-naive baseline.
