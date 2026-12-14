# Machine Learning Foundations: Framing, Generalization and Linear Models

## The problem

A team wants to "use ML to reduce churn". Months later they have a model with 99% accuracy that changes nothing. The model predicts churn that has effectively already happened, by using features recorded after customers decided to leave, and nobody defined what action the predictions would drive. Most ML failures are failures of framing, data and evaluation, not of algorithms. Engineers who understand the foundations can tell when ML is the right tool, build sound baselines, and catch the mistakes that make impressive offline numbers worthless in production.

## First principle: machine learning fits a function from examples so that it generalizes to new, unseen data; everything — data splits, model capacity, regularization and evaluation — serves that goal of generalization, and the objective must match the decision the model supports

## When to use machine learning

ML suits problems where:

- the rules are too complex or too many to write by hand, for example spam, image recognition, ranking or fraud patterns;
- there are many examples of the input and the desired output, or a measurable signal of success;
- some errors are acceptable, and there is a way to handle them;
- the patterns change over time, and retraining is easier than rewriting rules.

ML is a poor choice when:

- a simple rule or SQL query works;
- the decision must be fully explainable by rules, for example some regulatory calculations;
- there is little data;
- every error is unacceptable and cannot be caught.

Martin Zinkevich's "Rules of Machine Learning" (Google) gives the classic advice: start with a heuristic, launch a simple model, and build the measurement pipeline before chasing model sophistication.

Today, many tasks that used to require training a custom model can start with a pre-trained large language model and a prompt: classification of text, extraction, summarization (Book 10). Train custom models when you need lower cost and latency at scale, higher accuracy on a narrow task, or work with structured (tabular) data, where classic ML still wins.

## Types of learning

| Type | Data | Examples |
|---|---|---|
| **Supervised** | Inputs with labels | Fraud yes/no (classification), delivery time in minutes (regression), ranking search results |
| **Unsupervised** | Inputs only | Customer segmentation (clustering), anomaly detection, dimensionality reduction (PCA, Book 30) |
| **Self-supervised** | Labels derived from the data itself | Language models predicting the next token; image models predicting masked patches — how foundation models are pre-trained |
| **Reinforcement learning** | Actions, environment, rewards | Game playing, robotics, recommendation policies, RLHF for LLM alignment (Chapter 5) |

## Framing a problem

Write down, before collecting data:

1. **The decision**: "Each Monday, choose 500 customers for retention calls."
2. **The prediction that supports it**: "Probability each active customer cancels in the next 30 days."
3. **The label definition**: "Cancelled subscription between day t and t + 30, where t is the prediction date."
4. **The features available at prediction time**: only information known at t. **Leakage** is the use of information from after t, or information that encodes the label. A "cancellation reason" field is a perfect predictor and is useless, because it only exists after cancellation.
5. **The success metric**: offline (precision among the top 500 predictions) and online (reduction in churn among contacted customers compared with a randomized holdout).
6. **The baseline**: "Contact the 500 customers with the largest drop in usage", a simple rule. The model must beat it.

## Data splits and generalization

A model is useful only if it performs well on data it has not seen. Split the data:

- **Training set**: fit the parameters.
- **Validation set**: choose hyperparameters and models, and decide when to stop.
- **Test set**: estimate final performance **once**, at the end. Using it repeatedly for decisions turns it into a validation set, and its estimate becomes optimistic.

**Cross-validation** (k-fold) rotates the validation fold through the training data. It gives a more reliable estimate with its spread, which is useful for small datasets.

How you split matters as much as whether you split:

- **Time-based splits** for anything temporal: train on the past and validate on the future. A random split lets the model learn from future data, and it overestimates performance (temporal leakage).
- **Group splits**: keep all rows of one customer, patient or session in the same split. Otherwise the model memorizes individuals and appears to generalize.
- **Stratification** keeps class proportions similar across splits, which matters for rare classes.

### Underfitting, overfitting and the bias–variance trade-off

- **Underfitting** (high bias): the model is too simple to capture the pattern. Both training and validation errors are high.
- **Overfitting** (high variance): the model memorizes training noise. Training error is very low, and validation error is much higher.

Decision trees of increasing depth on the scikit-learn breast cancer dataset (569 samples, 30 features, a 70/30 stratified split; run for this book with scikit-learn 1.8):

| Max depth | Training accuracy | Test accuracy |
|---|---|---|
| 1 | 0.932 | 0.889 |
| 3 | 0.980 | 0.901 |
| 5 | 0.997 | 0.912 |
| Unlimited | **1.000** | 0.906 |

The unlimited tree memorizes the training set perfectly, and does slightly worse on new data than depth 5. The gap between training and test performance is the signature of overfitting. Remedies:

- more data;
- simpler models or constraints, such as depth limits and fewer features;
- **regularization**;
- ensembles that average many models (Chapter 2);
- for neural networks, early stopping, dropout and data augmentation (Chapter 4).

Modern deep learning complicates the classic picture. Very large neural networks can fit training data perfectly and still generalize well ("double descent"), helped by implicit regularization from SGD and by huge datasets. For tabular data and classic models, the trade-off above remains the right mental model.

## Linear regression

Linear regression predicts a number as a weighted sum of features: ŷ = w₀ + w₁x₁ + … + wₙxₙ. Fitting minimizes the **mean squared error** with the least-squares solution or gradient descent (Book 30, Chapters 4–5).

Practical points:

- **Feature scaling** (standardization to mean 0 and standard deviation 1) matters for gradient-based training and for regularization, which penalizes weights on a common scale.
- **Interpretation**: a coefficient is the change in prediction per unit change in its feature, **holding the others fixed**. Correlated features (multicollinearity) make coefficients unstable and misleading.
- **Non-linear relationships** can be captured with feature transformations (log of price, polynomial terms, bins) while keeping a linear model.
- **Metrics**: RMSE (in the target's units, sensitive to large errors), MAE (robust to outliers), MAPE (percentage error; undefined near zero), R² (share of variance explained).

## Logistic regression

Logistic regression is the workhorse classifier. It computes a linear score and turns it into a probability with the **sigmoid** function: p = 1 / (1 + e^(−z)), with z = w·x + b. Training minimizes **log loss** (cross-entropy), which heavily penalizes confident wrong predictions.

On the breast cancer dataset, 5-fold cross-validated ROC AUC, run for this book:

| Model | Mean ROC AUC (± std over folds) |
|---|---|
| Standardized logistic regression | **0.9952** (± 0.0040) |
| Random forest, 300 trees | 0.9913 (± 0.0067) |
| Histogram gradient boosting | 0.9927 (± 0.0047) |

On this small, clean dataset, the simplest model is as good as the ensembles. The differences are within the fold-to-fold variation. Always try a well-tuned linear baseline: it is fast, interpretable and hard to beat on many problems.

```python
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import cross_val_score

model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
scores = cross_val_score(model, X, y, cv=5, scoring="roc_auc")
print(scores.mean(), scores.std())
```

Fitting the scaler **inside** the pipeline matters. Scaling with statistics computed on all the data before splitting leaks information from the validation folds into training. That is a subtle but common form of leakage.

## Regularization

Regularization adds a penalty on weight size to the loss:

- **L2 (ridge)**: λ Σ wᵢ². It shrinks all weights smoothly and handles correlated features well. It is the default in scikit-learn's LogisticRegression, where `C` is the inverse of λ.
- **L1 (lasso)**: λ Σ |wᵢ|. It drives many weights exactly to zero, which performs feature selection.
- **Elastic net** combines both.

The penalty strength is a **hyperparameter**, chosen on validation data, for example with `LogisticRegressionCV` or a grid search. Stronger regularization gives simpler models, more bias and less variance.

## Hyperparameter tuning

- **Grid search** is exhaustive and expensive. **Random search** finds good settings with fewer trials when only a few hyperparameters matter (Bergstra and Bengio). **Bayesian optimization** (Optuna, Hyperopt) models the response surface to choose promising trials.
- Tune on validation folds and report on the untouched test set. **Nested cross-validation** gives unbiased estimates when tuning and evaluating on small data.
- Be suspicious of large gains from tuning alone. They often reflect overfitting to the validation set when many configurations are tried.

!!! summary "Chapter summary"
    - Use ML when rules are infeasible, examples are plentiful and errors are manageable; start from heuristics and baselines; LLM prompting now covers many text tasks, while tabular and high-volume tasks still favour trained models.
    - Supervised, unsupervised, self-supervised and reinforcement learning differ by the signal available.
    - Frame the decision, prediction, label window, prediction-time features (no leakage), metrics and baseline before modelling.
    - Split train/validation/test; split by time and group where relevant; stratify rare classes; the test set is for one final estimate.
    - Overfitting shows as a train–test gap (a depth-unlimited tree: 1.000 train vs 0.906 test); remedy with data, simpler models, regularization and ensembles.
    - Linear and logistic regression are strong baselines (logistic regression matched ensembles at 0.995 AUC on breast cancer data); scale inside pipelines; L1/L2 regularization and careful tuning control capacity.

!!! exercise "Exercises"
    1. Write a one-page framing document (decision, prediction, label, features at prediction time, metrics, baseline) for an ML idea in your product.
    2. Reproduce the decision-tree depth experiment and plot training and validation accuracy against depth.
    3. Create a temporal dataset, compare random and time-based splits, and show how the random split overestimates performance.
    4. Demonstrate leakage by scaling before splitting versus inside a pipeline on a small dataset with cross-validation.
    5. Fit L1-regularized logistic regression with decreasing C and plot how many features remain non-zero.
