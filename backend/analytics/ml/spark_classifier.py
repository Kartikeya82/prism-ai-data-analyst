"""Classification on Spark MLlib, for a Parquet file too big to train on in pandas.

Same method as the pandas path where it can be: the columns are chosen by the same rules (on a
sample of the file), 5-fold stratified cross-validation, an 80/20 stratified held-out split, accuracy,
a confusion matrix, per-class figures and a macro one-vs-rest ROC AUC. Two models (logistic regression
and random forest; MLlib has no XGBoost). The result has the same shape as the pandas path's, so the
answer is written the same way. Predictors are the original columns (text columns are one-hot encoded
inside the pipeline). There is no row cap and no learning curve.

Folds and the split come from one stratified ordering: within each class, rows are put in a seeded
random order, and the first 20 % of each class is held out; the row's position mod 5 is its fold.
"""

import time

import numpy as np
import pandas as pd

from backend.analytics.ml import features as feat
from backend.analytics.ml import problem_detector
from backend.data.schema import typed

SEED = 42
FOLDS = 5
TEST_SHARE = 0.2
SAMPLE_ROWS = 20_000
MODELS = ("Logistic regression", "Random forest")
BASELINE_MARGIN = 0.01


def draw_sample(df, kinds: dict[str, str] | None, rows: int = SAMPLE_ROWS) -> pd.DataFrame:
    """About `rows` rows of the table as pandas, typed as the file was (used to pick columns and
    to cross-check the result)."""
    total = df.count()
    fraction = min(1.0, 1.2 * rows / max(total, 1))
    return typed(df.sample(False, fraction, SEED).limit(rows).toPandas(), kinds)


def _stages(numeric: list[str], text: list[str], name: str):
    from pyspark.ml.classification import LogisticRegression, RandomForestClassifier
    from pyspark.ml.feature import OneHotEncoder, StringIndexer, VectorAssembler

    stages, inputs = [], list(numeric)
    for column in text:
        stages += [
            StringIndexer(inputCol=column, outputCol=f"{column}__i", handleInvalid="keep"),
            OneHotEncoder(inputCol=f"{column}__i", outputCol=f"{column}__v"),
        ]
        inputs.append(f"{column}__v")
    stages.append(VectorAssembler(inputCols=inputs, outputCol="features", handleInvalid="skip"))
    if name == "Logistic regression":
        model = LogisticRegression(labelCol="label", maxIter=200, standardization=True)
    else:
        model = RandomForestClassifier(labelCol="label", numTrees=100, maxDepth=8, seed=SEED)
    from pyspark.ml import Pipeline

    return Pipeline(stages=[*stages, model])


def _prepare(df, target: str, sample: pd.DataFrame, features, task):
    """The Spark table to train on, with label (0..k-1 over the sorted classes), fold and test, and
    what was left out. Raises ValueError with a message for the user."""
    from pyspark.sql import Window
    from pyspark.sql import functions as F

    problem = problem_detector.detect(sample, target, task)
    if problem == "regression":
        raise ValueError(
            "Spark trains classifiers: the column to predict must be a yes/no or a category."
        )
    columns, excluded = feat.select(sample, target, features, frozenset())
    kinds = {
        c: (
            "numeric"
            if pd.api.types.is_numeric_dtype(sample[c]) or pd.api.types.is_bool_dtype(sample[c])
            else "text"
        )
        for c in columns
    }
    numeric = [c for c in columns if kinds[c] == "numeric"]
    text = [c for c in columns if kinds[c] == "text"]
    table = df.select(*columns, F.col(target).cast("string").alias("__target"))
    before = table.count()
    table = table.dropna()
    classes = sorted(r[0] for r in table.select("__target").distinct().collect())
    if len(classes) < 2 or len(classes) > problem_detector.MAX_CLASSES:
        raise ValueError(
            f"'{target}' has {len(classes)} classes; Prism supports 2 to {problem_detector.MAX_CLASSES}."
        )
    index = F.create_map(*[x for i, c in enumerate(classes) for x in (F.lit(c), F.lit(float(i)))])
    for c in numeric:
        table = table.withColumn(c, F.col(c).cast("double"))
    table = table.withColumn("label", index[F.col("__target")])
    by_class = Window.partitionBy("label")
    ordered = Window.partitionBy("label").orderBy(F.rand(SEED), F.monotonically_increasing_id())
    table = (
        table.withColumn("__pos", F.row_number().over(ordered) - 1)
        .withColumn("__n", F.count(F.lit(1)).over(by_class))
        .withColumn("test", F.col("__pos") < F.floor(F.col("__n") * TEST_SHARE))
        .withColumn("fold", F.col("__pos") % FOLDS)
        .drop("__target", "__pos", "__n")
        .coalesce(4)
        .cache()
    )
    n_used = table.count()
    return {
        "problem": problem,
        "columns": columns,
        "numeric": numeric,
        "text": text,
        "classes": classes,
        "excluded": excluded,
        "table": table,
        "n_rows": before,
        "n_used": n_used,
        "n_dropped": before - n_used,
    }


def _accuracy(predictions) -> float:
    from pyspark.ml.evaluation import MulticlassClassificationEvaluator

    return float(
        MulticlassClassificationEvaluator(labelCol="label", metricName="accuracy").evaluate(
            predictions
        )
    )


def _cross_validate(name: str, prepared: dict) -> dict:
    table, started, scores = prepared["table"], time.perf_counter(), []
    for fold in range(FOLDS):
        fitted = _stages(prepared["numeric"], prepared["text"], name).fit(
            table.filter(table.fold != fold)
        )
        scores.append(_accuracy(fitted.transform(table.filter(table.fold == fold))))
    return {
        "name": name,
        "fold_scores": scores,
        "cv_mean": float(np.mean(scores)),
        "cv_std": float(np.std(scores)),
        "train_seconds": time.perf_counter() - started,
    }


def _evaluate(name: str, prepared: dict) -> dict:
    from pyspark.ml.evaluation import BinaryClassificationEvaluator
    from pyspark.ml.functions import vector_to_array
    from pyspark.sql import functions as F

    table, k = prepared["table"], len(prepared["classes"])
    train, test = table.filter(~table.test), table.filter(table.test)
    scored = _stages(prepared["numeric"], prepared["text"], name).fit(train).transform(test).cache()
    matrix = np.zeros((k, k), dtype=int)
    for row in scored.groupBy("label", "prediction").count().collect():
        matrix[int(row["label"]), int(row["prediction"])] = row["count"]
    accuracy = float(np.trace(matrix) / matrix.sum())
    probabilities = scored.select("label", vector_to_array("probability").alias("p"))
    areas = []
    for i in range(k if k > 2 else 1):
        score = F.col("p")[i if k > 2 else 1]
        truth = (F.col("label") == (i if k > 2 else 1)).cast("double")
        frame = probabilities.select(score.alias("score"), truth.alias("label"))
        areas.append(
            BinaryClassificationEvaluator(
                rawPredictionCol="score", metricName="areaUnderROC"
            ).evaluate(frame)
        )
    # The pandas path's per-class report, from the matrix.
    truth_total, said_total = matrix.sum(axis=1), matrix.sum(axis=0)
    report = []
    for i, label in enumerate(prepared["classes"]):
        hit = matrix[i, i]
        precision = hit / said_total[i] if said_total[i] else 0.0
        recall = hit / truth_total[i] if truth_total[i] else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        report.append(
            {
                "class": label,
                "precision": float(precision),
                "recall": float(recall),
                "f1": float(f1),
                "support": int(truth_total[i]),
            }
        )
    return {
        "model": name,
        "n_train": int(train.count()),
        "n_test": int(matrix.sum()),
        "confusion_matrix": matrix.tolist(),
        "accuracy": accuracy,
        "roc_auc": float(np.mean(areas)),
        "report": report,
    }


def train(
    df, target: str, features, task, model: str | None, kinds: dict[str, str] | None
) -> tuple[dict, pd.DataFrame]:
    """The result, and the sample of the file that was used to pick the columns (for the check)."""
    from pyspark.sql import functions as F

    sample = draw_sample(df, kinds)
    prepared = _prepare(df, target, sample, features, task)
    try:
        names = [model] if model else list(MODELS)
        results = [_cross_validate(n, prepared) for n in names]
        best = max(results, key=lambda r: r["cv_mean"])
        counts = prepared["table"].groupBy("label").count().collect()
        floor = max(r["count"] for r in counts) / prepared["n_used"]
        output = {
            "problem": prepared["problem"],
            "target": target,
            "columns": prepared["columns"],
            "predictors": prepared["columns"],
            "classes": prepared["classes"],
            "metric": "accuracy",
            "models": results,
            "best": best["name"],
            "baseline": float(floor),
            "no_better_than_baseline": bool(best["cv_mean"] <= floor + BASELINE_MARGIN),
            "evaluation": _evaluate(best["name"], prepared),
            "n_rows": prepared["n_rows"],
            "n_used": prepared["n_used"],
            "sampled": False,
            "n_dropped": prepared["n_dropped"],
            "dropped_rows_warning": feat.dropped_warning(prepared["n_dropped"], prepared["n_rows"]),
            "dropped_first": [],
            "excluded": prepared["excluded"],
        }
    finally:
        prepared["table"].unpersist()
    return output, sample
