# Phase 3 decisions

Phase 3 (Weeks 10-16) is built one week at a time: each week is built, its "Done when" check is run
and shown, and the next week waits for the user's yes (user's choice, 6 Dec 2026).

Agreed for the whole phase (6 Dec 2026):
- **Cross-validation (Week 14):** stratified 5-fold for classifiers, plain 5-fold for regressors.
  The plan's "5-fold stratified" does not apply to a numeric target.
- **Libraries:** scikit-learn, statsmodels, xgboost and shap are approved; each is added in the
  week that needs it. Week 10 needs none of them.
- **Tools offered to the model:** only those that fit the step, so the tool list does not triple
  its token cost. Not needed yet (10 tools); to be done when Week 11-14 tools arrive.

## Week 10: data cleaning

Tools (`orchestration/tools/cleaning_tools.py`, interface written before the code):
`detect_issues`, `propose_cleaning_plan`, `apply_cleaning_plan`. The first two are routed by fixed
phrases ("clean this dataset", "check the data quality") and offered to the model. The third is
never offered: only the approval button reaches it, with step ids the user ticked; the server keeps
the authoritative steps of each plan.

User's choices:
- Defaults: duplicates, median/most-frequent fills and text-to-number/date conversions are on;
  dropping a column over 50% missing is off until chosen. No claim of "missing at random" is made,
  since Prism cannot test it.
- Versions: Parquet files (`name_v2.parquet`), each a dataset of its own in the registry with a row
  in `versions` (parent, steps, row counts). The chat switches to the new version.
- A SQLite table can be checked but never cleaned: connections stay read-only.
- Model sees `detect_issues` and `propose_cleaning_plan`, in addition to the routing phrases.

Rules (no model involved): a text column is converted when at least 95% of its values parse and none
has a leading zero (007 stays text); dates need a digit and a non-digit. Median for numeric gaps,
most frequent value (first alphabetically on a tie) for text and yes/no. Dates with gaps are
reported, not filled. A converted column is filled in a second "clean" round. Steps run in a fixed
order: drop columns, convert, drop duplicates, fill; values such as the median are recomputed on the
data as it then stands, so a proposal's figure can differ from the applied one.

Checks: counts and fill values are recomputed with pandas; applying replays every step in pandas and
compares row counts, step figures, remaining gaps and the whole table, then reads the written file
back. How many values a conversion cannot read comes from pandas alone and is labelled so. A failed
check writes no version.

## Week 11: encoding, scaling, new columns

Same flow as Week 10: `encode_categorical`, `scale_numeric` and `create_features`
(`orchestration/tools/transform_tools.py`) only propose steps; the user ticks, and the existing
approval endpoint applies them with `apply_transformations`, writing a new `_vN` Parquet version.
The server stores which tool made each plan, so the right applier runs.

User's choices (6 Dec 2026):
- A column with gaps is skipped and reported ("fill them first"); date parts keep a gap as missing.
- One-hot keeps all k columns (no dropped first column). Scaling is standard by default; "normalise"
  or "min-max" in the user's words gives 0-1; "one-hot encode x" / "label encode x" overrides the method.
- No new library: numpy computes, pandas verifies. scikit-learn waits for Week 13.
- A separate `tests/test_features.py` (the plan lists only encoding and scaling tests).

Rules: text column with 10 or fewer distinct values becomes one column each, more become label codes
in alphabetical order; a column whose values are all different is proposed but off. Numeric columns
are standardised (population std) or rescaled; identifier-like columns (named id, whole numbers, all
different) and label codes from an earlier version are off. Date parts for every date column; a log
for each numeric column with skewness over 1 and all values above 0; squares and products only for
columns the user names. A new column that would clash with an existing name is skipped.

Tools offered to the model: the five data-preparation tools (Weeks 10-11) are shown to the model only
when the question contains preparation words (clean, missing, encode, scale, feature, ...), so an
ordinary question does not pay for them (`graph.offered`). Strict phrases still route without a model.

## Week 12: hypothesis tests

`run_hypothesis_test` (`orchestration/tools/stats_tools.py`, `backend/analytics/stats/`). The user
approved the planner's rules (6 Dec 2026): rules pick the test, never the model, which supplies at
most column names.
- Numeric `value` by categorical or yes/no `group`: Shapiro-Wilk (D'Agostino-Pearson from 5,000
  values) per group and Levene (median-centred) decide. Two groups: Student t-test if all are
  normal with equal variances, Welch's if normal with unequal variances, Mann-Whitney U otherwise
  (asymptotic, tie and continuity corrected). Three to 30 groups: one-way ANOVA if all normal with
  equal variances, otherwise Kruskal-Wallis (tie-corrected). Groups with fewer than 3 values are left
  out and named.
- Two categorical columns: chi-squared test of independence, no Yates correction, with a warning
  when any expected count is under 5.
- Effect sizes: Cohen's d (pooled, or average variance for Welch), rank-biserial r, eta squared,
  epsilon squared, Cram\u00e9r's V. Every finding states p, the effect size and n.
- numpy computes the statistics and scipy.special the p-values; the verifier recomputes everything
  with scipy.stats to within 1e-6. Normality p-values are scipy alone and labelled so.
- Phrases such as "is there a significant difference in X between Y" route without a model, and a
  plural group name ("regions") matches its column. Boxes by group, or a table of counts, are drawn
  and checked against the data.

## Week 13: regression

`run_regression` (`orchestration/tools/regression_tools.py`, `backend/analytics/stats/regression.py`,
shared column rules in `backend/analytics/ml/features.py`). One tool instead of two: a rule picks
linear (numeric target) or logistic (yes/no or two-valued text target); the model supplies at most
the target and the predictors it names. The user approved the rules (6 Dec 2026).
- Predictors: columns that cannot help are left out and reported with the reason: the target itself,
  columns an earlier step made from it, dates ("add date parts first"), one-value columns,
  identifier-like columns, text columns with more than 10 values ("label-encode it first"). Text
  columns of up to 10 values become 0/1 columns with the first level as the baseline; up to 30
  predictors. Rows with a gap in a used column are dropped and counted (a warning above 20 %);
  nothing is filled in.
- Linear: statsmodels OLS, with coefficient, standard error, t, p, R-squared, adjusted R-squared,
  Durbin-Watson (with its reading) and the VIF of every predictor (flagged above 10). Charts:
  residuals against fitted, normal Q-Q, spread of the residuals (every k-th point above 5,000).
- Logistic: unpenalised scikit-learn fit (tight tolerance), coefficients with odds ratios, accuracy,
  ROC AUC, confusion matrix and per-class precision, recall and F1. These are measured on the rows
  used to fit and are labelled in-sample. Refused: classes of fewer than 5 rows, perfectly
  separable classes, a fit that does not converge ("scale the numeric columns first").
- Verifier: the design is rebuilt with pandas and refitted with numpy least squares (coefficients,
  se, t, p, R-squared, Durbin-Watson, VIF to 1e-6; chart values against the refit). The logistic fit
  is checked against statsmodels Logit (coefficients to 1e-4), the confusion matrix against
  pandas, AUC and per-class figures against scikit-learn.
- "What factors affect X", "which columns predict X" and "run a linear/logistic regression of X"
  route without a model. The citation always ends "An association in these figures is not a cause."
- New libraries: scikit-learn, statsmodels, xgboost (`xgboost-cpu` on Linux). The sandbox now caps
  OpenMP, MKL and numexpr threads too; a test fits all three libraries under the 2 GB limit
  (checked in Docker on Linux).

## Week 14: model training and comparison

`compare_models`, `train_classifier`, `train_regressor` (`orchestration/tools/ml_tools.py`,
`backend/analytics/ml/{problem_detector,trainer,comparator,evaluator}.py`). The user approved the
planner's decisions (6 Dec 2026).
- Problem type by rule from the target: yes/no or two values = binary; 3 to 10 text values =
  multiclass; a number = regression. A number with 3 to 10 whole values is ambiguous and is not
  guessed: the answer asks for "classify X" or "predict X as a number" (both route without a model).
  More than 10 classes, dates and one-value targets are refused.
- Fixed menu, every seed 42: classifiers logistic regression (standardised first so that it
  converges), random forest (100 trees), XGBoost; regressors linear regression (the plan's menu names
  only logistic regression, which does not apply to a number), random forest, XGBoost.
- 5-fold cross-validation, stratified for classifiers (each class needs at least 5 rows), plain for
  regressors. Score: accuracy, or RMSE. Best = highest accuracy or lowest RMSE; when it is within 0.01
  of always guessing the most common class (or no better than the mean's RMSE) the answer says so.
- Held-out evaluation: the best model is refitted on 80 % of the rows and scored on the other 20 %
  (stratified for classifiers): confusion matrix, accuracy (re-derived from the matrix, must agree
  within 0.001), ROC AUC (one-vs-rest macro for more than two classes), per-class precision, recall
  and F1; RMSE, MAE and R-squared for a regressor.
- `evaluate_model` is the evaluation step inside every run rather than a tool of its own, so the model
  has one tool to choose. At most 20,000 rows are used, a stratified random sample, and the answer states it. No
  model is saved; Week 15 refits with the same seeds. The worst case measured (20,000 rows, 29
  predictors) takes about 30 s of the 60 s limit, most of it the random forest.
- Verifier: fold figures from the fold scores, the first (cheap) model's five folds replayed with a
  separate loop, and the held-out figures derived again from a refit with pandas, scikit-learn and
  ranks (AUC to 1e-6). A chart of cross-validation scores with their standard deviations is drawn and
  checked. The confusion matrix, ROC curve and residual charts for models are Week 15, as in the plan.

## Clustering (added to Phase 3; the plan has no clustering tool)

`cluster_data` (`orchestration/tools/cluster_tools.py`, `backend/analytics/ml/clustering.py`). The
user approved the scope on 7 Dec 2026: k-means with silhouette only (no hierarchical or DBSCAN), a
chart and verifier like the other tools, and its mention in the interface.
- Columns: the numeric columns that vary and are not identifier-like, standardised (mean 0, standard
  deviation 1) so that units do not decide the groups. Text and yes/no columns are left out; name
  columns to choose them. Rows with a gap are dropped and counted, nothing is filled in. At most
  3,000 rows are used, a seeded random sample, because the silhouette needs every pairwise distance.
- k is the one from 2 to 8 with the highest silhouette (the smaller on a tie). Every seed is 42.
  Cluster 1 is the largest. Separation is labelled by silhouette (Kaufman and Rousseeuw): 0.7 or more
  strong, 0.5 or more reasonable, less is weak and the answer says the rows do not form real groups.
  The first thresholds tried (0.5 and 0.25) called plain random noise "reasonable", so they were raised.
- Output: silhouette and inertia for every k, a profile per cluster (size, share, column means in the
  data's own units, the two columns that set it apart most), a chart of the rows on their first two
  principal components and a chart of silhouette by k.
- Verifier: each k's silhouette is recomputed from its definition with scipy distances, inertia from
  pandas group means, sizes, shares, means and distinctive columns with pandas, explained variance
  with sklearn's PCA. The chart traces are checked against the verifier's own labels. The cluster
  assignments themselves come from scikit-learn's KMeans alone and are not cross-checked; the
  citation says so. Inertia is worked out from the final labels, because KMeans' own figure belongs
  to its last centres one step earlier (the verifier caught this on the retail data).
- Reaches the chat by rule ("find clusters", "segment the customers", "run k-means clustering") and
  offers the tool to the model for questions about clusters or segments.

## Week 15: importance, SHAP and model charts

`explain_model` (`orchestration/tools/ml_tools.py`, `backend/analytics/ml/{importance,shap_explainer}.py`).
"Explain the best model" refers to the last model question: the graph copies that turn's target,
columns and task (`graph._explain_route`), and the comparison is run again (same seeds, same best
model). With no earlier model question the answer says so.
- Importance by the model's own measure: mean decrease in impurity (forest), gain (XGBoost),
  absolute standardised coefficients (logistic and linear regression, so that units do not matter).
  The citation states the method and a one-sentence description, as in the plan.
- SHAP (`shap` 0.54): TreeExplainer for the forest and XGBoost, LinearExplainer for the linear
  models, on up to 200 held-out rows (every k-th row). A multiclass chart shows the largest class.
- Charts, each checked: importance bar, SHAP bar, beeswarm, one row's contributions (the plan's force
  plot, drawn as bars), confusion matrix, ROC curve (binary), actual against predicted and residuals
  (regression), and the model comparison.
- Verifier: importance recomputed a second way (per-tree averages, XGBoost gain, a numpy
  standardised fit); SHAP checked for its defining property, base value plus a row's values equals
  the model's own output (1e-3); every chart compared with figures derived again from a refit
  (ROC area against the AUC, confusion matrix against pandas).
- SHAP and importance describe what the model relies on, not what causes the outcome; the
  citation says so.

## Week 16: integration

`tests/test_phase3_acceptance.py` runs upload, clean, encode, scale, predict and explain through the
API on three datasets: the demo retail file (50,000 rows, "will an order be returned"), a synthetic
medical file with a 6 % positive class, missing values and repeated rows, and a synthetic
house-price file. Only the cleaning approval is manual (the test ticks the default boxes). Every
response must carry a finding, method citation, code and a validation indicator that is not "fail".
Worst measured time of one model question (20,000 rows, 29 predictors): about 30 s to compare and 35 s
to explain, against the 60 s sandbox limit.

## Added after Phase 3 (user's requests, 6 Dec 2026)

- **Rescaled-column warning.** When an answer is about a column that an approved scaling step
  standardised or rescaled to 0-1 (found from the dataset's version history), the finding and the
  method citation say so: sums, averages and errors are then not in the original units, and
  regression coefficients are per standard deviation. A model's own errors are flagged only when the
  target was rescaled. Cleaning and transform tools are not flagged.
- **Model menu** (`ModelMenu.tsx`, `backend/api/models.py`, `orchestration/llm/custom.py`). A header
  button shows the model for each tier (picks the analysis tool; words the finding) and lets the user
  add any OpenAI-compatible model: name, address, model id, key. User's choices: saved in
  `.prism/models.json` (git-ignored); any model, chosen per tier. The key is read only by the backend
  and shown in the browser only as its last four characters. The address must be https, or
  http://localhost for a model on this computer (no key needed). OpenRouter models must end in
  `:free`. A model is used by a tier only after one small test call (a tool call for the tool tier),
  and a failure changes nothing. "The .env default" restores the earlier choice. All model calls
  still go through `complete()`.
