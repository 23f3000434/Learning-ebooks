# Trees, Ensembles, Feature Engineering and Unsupervised Learning

## The problem

Most business data is tabular: transactions, customers, events, prices, logs. On tabular data, gradient-boosted trees, not deep neural networks, win most Kaggle competitions and power most production models for fraud, credit risk, pricing, ranking and forecasting. Their accuracy depends far more on features — what information is available and how it is represented — than on tuning. This chapter covers the models and techniques that do most of the practical ML work.

## First principle: tree ensembles learn non-linear interactions from tabular features with little preprocessing, and their quality is bounded by the information in the features — so most effort should go into correct, leakage-free, informative features

## Decision trees

A decision tree splits data recursively on feature thresholds, choosing each split to make the resulting groups as pure as possible. Purity is measured by Gini impurity or entropy for classification, and by variance for regression.

```text
                 amount > 25,000?
                /                \
             no                   yes
    new_device?                  country_mismatch?
     /     \                       /          \
   no      yes                   no            yes
 0.2%     3.1%                  1.8%          41.0%    ← fraud rate in each leaf
```

Strengths:

- handle mixed feature types and missing values;
- need no feature scaling;
- capture interactions ("large amount **and** country mismatch");
- are readable when shallow.

Weakness: a single deep tree overfits (Chapter 1) and is unstable, because small data changes produce different trees.

## Ensembles

### Random forests (bagging)

A random forest trains hundreds of trees, each on a bootstrap sample of the rows (sampling with replacement), and each split considers a random subset of features. It averages their predictions. Averaging many decorrelated, high-variance trees reduces variance dramatically. Random forests are robust, need little tuning, and parallelize well. The rows left out of each tree's bootstrap sample give a free "out-of-bag" validation estimate.

### Gradient boosting

Gradient boosting builds trees **sequentially**. Each new tree fits the errors (gradients of the loss) of the ensemble so far, and its contribution is scaled by a learning rate. With careful regularization, boosting usually achieves the best accuracy on tabular data.

Major implementations:

| Library | Notes |
|---|---|
| **XGBoost** | Regularized boosting, sparse-aware, distributed; long the competition standard |
| **LightGBM** | Histogram-based, leaf-wise growth, very fast on large data; native categorical support |
| **CatBoost** | Ordered target statistics for categorical features (reducing target leakage), symmetric trees, strong defaults |
| scikit-learn `HistGradientBoosting*` | LightGBM-style histograms; good defaults; native missing-value and categorical handling |

Key hyperparameters:

- **number of trees and learning rate**: lower rates need more trees and generalize better; use early stopping on a validation set to choose the count;
- **tree complexity**: max depth or number of leaves, minimum samples per leaf;
- **row and column subsampling**;
- **L1/L2 regularization** on leaf values.

```python
import lightgbm as lgb

model = lgb.LGBMClassifier(
    n_estimators=5000, learning_rate=0.03, num_leaves=63, min_child_samples=50,
    subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0)
model.fit(X_train, y_train,
          eval_set=[(X_valid, y_valid)], eval_metric="auc",
          callbacks=[lgb.early_stopping(200)])            # stops when validation AUC stops improving
```

Why trees beat neural networks on tabular data, as studied by Grinsztajn et al. (2022):

- tabular features are heterogeneous and often irregular, with thresholds and interactions;
- they include uninformative columns;
- typical datasets are small to medium in size.

Trees handle all of this naturally. Neural networks are competitive with heavy tuning or very large data, and newer tabular foundation models such as TabPFN do well on small datasets.

## Feature engineering

Features encode domain knowledge in a form the model can use.

| Technique | Example |
|---|---|
| **Aggregations over windows** | Orders in last 7/30/90 days; average order value; days since last order |
| **Ratios and differences** | This order's amount ÷ customer's average; price vs category median |
| **Time features** | Hour of day, day of week, holiday flags, days to month end (for payroll-driven spending) |
| **Velocity features** (fraud) | Transactions from this card in the last 10 minutes; distinct merchants in the last hour |
| **Text** | TF-IDF, keywords, or embeddings from a language model (Book 10) |
| **Geographic** | Distance between delivery address and restaurant; region-level statistics |
| **Graph features** | Shared devices or addresses with known fraud accounts |

### Categorical variables

- **One-hot encoding** works for low-cardinality features: a few dozen categories at most.
- **Target encoding** replaces a category with the mean of the label for that category. It is powerful for high-cardinality features such as merchant ID or postcode, and dangerous: computing it on the training rows themselves leaks the label. Compute it **out-of-fold** (from other folds) with smoothing toward the global mean. CatBoost's ordered statistics automate this.
- **Native categorical support** in LightGBM, CatBoost and HistGradientBoosting usually works well without manual encoding.
- **Embeddings** of categories, learned by neural networks, suit very high cardinality, such as items in recommender systems.

### Missing values

Trees in XGBoost, LightGBM and HistGradientBoosting learn which branch missing values should follow. For other models, impute with the median, the mode or model-based imputation, and add a "was missing" indicator. Missingness itself is often informative: a missing phone number can correlate with fraud.

### Leakage: the most expensive mistake

Leakage makes offline results look excellent and production results poor. Forms to check for:

- **Target leakage**: features that are consequences of the label. Examples: "refund_issued" when predicting fraud, "discharge_code" when predicting hospital readmission.
- **Temporal leakage**: features computed with data from after the prediction time. Example: "customer's total orders" computed over all time, including after the prediction date. Use **point-in-time** feature computation (Book 28, Chapter 6).
- **Train/test contamination**: duplicate or near-duplicate rows across splits, or scalers and encoders fit on all the data before splitting.
- **Proxy leakage**: IDs or timestamps that encode the label because of how the data was collected. For example, all fraud cases were loaded in a later batch and got higher IDs.

A model that is "too good", say an AUC of 0.99 on a hard problem, or one dominated by a single feature, is a strong signal to look for leakage.

## Interpreting models

- **Feature importance**: built-in split-gain importances are biased toward high-cardinality features. **Permutation importance**, which measures the drop in validation performance when one feature is shuffled, is more reliable.
- **SHAP values** attribute each prediction to features using Shapley values from game theory. TreeSHAP computes them exactly and quickly for tree ensembles. Use them to explain individual decisions ("flagged mainly because of a country mismatch and a new device") and global patterns. They are also useful for debugging leakage and bias.
- **Partial dependence and ICE plots** show how predictions change with one feature.
- Regulated decisions such as credit may require **reason codes** for adverse actions, and sometimes inherently interpretable models such as scorecards or monotonic-constrained gradient boosting.

## Unsupervised learning

### Clustering

- **k-means** partitions data into k clusters by minimizing distances to cluster centres. It is fast and assumes roughly spherical clusters of similar size. Choose k with domain needs, the elbow method or silhouette scores. Scale features first.
- **DBSCAN and HDBSCAN** find clusters of arbitrary shape by density and label sparse points as noise. They suit geospatial data and anomaly detection.
- **Hierarchical clustering** builds a tree of merges (a dendrogram).
- For text and images, cluster **embeddings** to discover topics and duplicates, for example grouping support tickets by issue.

Clusters are descriptions, not truths. Validate that segments are stable across samples and actionable for the business.

### Anomaly detection

Approaches for finding unusual transactions, metrics or behaviour without labels:

- **Statistical baselines**: z-scores, or robust ones based on median and MAD, plus seasonal decomposition for metrics with daily and weekly patterns (Book 30, Chapter 3).
- **Isolation forests**: anomalies are isolated by fewer random splits.
- **Autoencoders**: a high reconstruction error indicates unusual inputs.
- **Distance or density methods**: k-nearest-neighbour distance, local outlier factor.

In production, anomaly detectors face the base-rate problem (Book 30, Chapter 2). Tune for precision, add context, and combine them with rules and human review.

### Dimensionality reduction

PCA (Book 30, Chapter 4) is linear. **UMAP** and **t-SNE** are non-linear and preserve local neighbourhoods for 2-D visualization of embeddings. Do not read distances between clusters in t-SNE plots as meaningful.

## Recommendation and ranking, briefly

Recommenders combine several techniques:

- **collaborative filtering** (matrix factorization, Book 30; two-tower neural models producing user and item embeddings);
- **content features**;
- **learning-to-rank** models (LambdaMART with gradient-boosted trees) trained on clicks and purchases with ranking metrics such as NDCG.

A common production architecture has two stages:

1. **Candidate generation**: retrieve hundreds of items from millions with embeddings and ANN search.
2. **Ranking**: score those candidates with a heavier model using rich features.

Business rules for diversity, freshness and availability are applied after ranking. Feedback loops are a known risk, because a model trained on its own recommendations reinforces popularity. Exploration traffic and counterfactual evaluation counter them.

!!! summary "Chapter summary"
    - Decision trees split on thresholds, handle mixed and missing data, and capture interactions but overfit alone.
    - Random forests average decorrelated bootstrap trees; gradient boosting (XGBoost, LightGBM, CatBoost, HistGradientBoosting) fits residuals sequentially with learning rate, tree limits, subsampling and early stopping — usually best on tabular data.
    - Features carry the signal: windowed aggregates, ratios, time, velocity, text embeddings, geography and graph features; encode categoricals with one-hot, out-of-fold target encoding or native support; missingness can be informative.
    - Leakage (target, temporal, contamination, proxy) is the costliest mistake; "too good" results demand investigation; use point-in-time features.
    - Interpret with permutation importance, SHAP, partial dependence and reason codes.
    - Unsupervised methods: k-means, HDBSCAN, hierarchical clustering, anomaly detection (statistical, isolation forest, autoencoders) and UMAP/t-SNE; recommenders use candidate generation plus learning-to-rank, watching feedback loops.

!!! exercise "Exercises"
    1. Train logistic regression, random forest and LightGBM on a tabular dataset (e.g. a public credit or churn dataset) with early stopping and compare validation AUC.
    2. Add windowed aggregate features computed point-in-time, and measure the improvement over static features.
    3. Implement out-of-fold target encoding for a high-cardinality feature and show the leakage of naive target encoding.
    4. Compute SHAP values for the best model and explain three individual predictions in plain language.
    5. Cluster support-ticket texts using embeddings and HDBSCAN, and name the clusters from their most typical members.
