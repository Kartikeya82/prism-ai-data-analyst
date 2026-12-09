"""Model training and comparison. The interface was agreed before any computation was written.

The problem type (binary, multiclass, regression) is decided by rules from the target column; the
model menu is fixed (logistic or linear regression, random forest, XGBoost). A model supplies at most
the target and predictors it names. Nothing is saved: a model is refitted when needed.
"""

from typing import Literal, TypedDict

import numpy as np

from backend.analytics.charts import model_charts
from backend.analytics.charts.plotly_charts import Chart
from backend.analytics.ml import (
    comparator,
    evaluator,
    importance,
    learning_curve,
    sampling,
    shap_explainer,
    trainer,
)
from backend.analytics.validation import verifier
from backend.analytics.validation.curve_verifier import verify_learning_curve
from backend.data import versions
from backend.execution import sandbox
from orchestration.tools.eda_tools import (
    _NAMES,
    SourceInput,
    ValidationResult,
    _kinds,
    _load,
    _locate,
    _spec,
)
from orchestration.tools.regression_tools import Excluded, _derived

# Training the whole menu takes tens of seconds, and over a minute on a busy or throttled computer,
# so the model tools get longer than the sandbox's usual 60 seconds.
ML_TIMEOUT = 180

Task = Literal["classification", "regression"]
ModelName = Literal["Logistic regression", "Linear regression", "Random forest", "XGBoost"]


class MlInput(SourceInput, total=False):
    """`target` is the column to predict; `features` the columns to use (all usable ones if absent).
    `task` is set only when the user said "classify X" or "predict X as a number"."""

    target: str
    features: list[str] | None
    task: Task | None
    model: ModelName  # train_classifier and train_regressor only


class ModelScore(TypedDict):
    name: str
    cv_mean: float  # accuracy, or RMSE for a regressor
    cv_std: float
    fold_scores: list[float]  # 5 of them
    train_seconds: float  # for all five folds


class Evaluation(TypedDict, total=False):
    """Scored on the 20 % of rows held out (a fixed split), by a model fitted on the other 80 %."""

    model: str
    n_train: int
    n_test: int
    confusion_matrix: list[list[int]]  # rows are the actual class, columns the predicted
    accuracy: float  # re-derived from the matrix; they must agree within 0.001
    roc_auc: float  # one-vs-rest macro average for more than two classes
    report: list[dict]  # per class: precision, recall, f1, support
    rmse: float
    mae: float
    r2: float


class MlOutput(TypedDict, total=False):
    """problem: binary (2 values), multiclass (3 to 10) or regression. 5-fold cross-validation,
    stratified for a classifier. At most 20,000 rows are used, a stratified sample (sampled). Rows
    with a gap are dropped and counted. best: the highest accuracy, or the lowest RMSE; it is flagged
    if it is no better than guessing (baseline). Verified: fold figures, a replay of the first
    model's folds, and the held-out figures from a refit."""

    problem: str
    target: str
    columns: list[str]
    predictors: list[str]
    classes: list[str]
    metric: str
    models: list[ModelScore]
    best: str
    baseline: float
    no_better_than_baseline: bool
    evaluation: Evaluation
    n_rows: int  # rows with no gap
    n_used: int  # after the cap
    sampled: bool
    n_dropped: int
    dropped_rows_warning: str | None
    dropped_first: list[str]
    excluded: list[Excluded]
    validation: ValidationResult
    charts: list[Chart]
    memory: dict  # how the table was loaded: see _memory
    learning_curve: dict  # the best model at growing sample sizes: see learning_curve.py


class ExplainOutput(MlOutput, total=False):
    """MlOutput plus `importance` ({method, description, items}: scores that add up to 1) and `shap`
    ({method, output, base_value, n_rows, mean_abs, row}). SHAP values are for up to 200 held-out
    rows; each row's values plus the base value equal the model's output (checked to 1e-3). Charts:
    importance, SHAP bar, beeswarm, one row's contributions, then the model's performance."""

    importance: dict
    shap: dict


def compare_models(args: MlInput) -> MlOutput:
    """Trains the whole menu, picks the best by cross-validation and evaluates it on held-out rows."""
    return _run(args, None)


def train_classifier(args: MlInput) -> MlOutput:
    """One model of the menu on a yes/no or category column: its cross-validation and held-out figures."""
    return _run(args, args["model"], "classification")


def train_regressor(args: MlInput) -> MlOutput:
    """One model of the menu on a numeric column: its cross-validation and held-out figures."""
    return _run(args, args["model"], "regression")


def _run(args: MlInput, model: str | None, task: str | None = None) -> MlOutput:
    return sandbox.run(
        _train,
        _locate(args),
        args["target"],
        args.get("features"),
        task or args.get("task"),
        model,
        versions.history(args["dataset_id"]) if "dataset_id" in args else [],
        _kinds(args),
        timeout=ML_TIMEOUT,
    )["result"]


def _compute(frame, target: str, features, task, model, history) -> tuple[dict, dict]:
    prepared = comparator.prepare(frame, target, features, _derived(frame, target, history), task)
    if model and model not in (
        trainer.REGRESSORS if prepared["problem"] == "regression" else trainer.CLASSIFIERS
    ):
        raise ValueError(f"{model} does not fit a {prepared['problem']} problem.")
    result = comparator.compare(prepared, [model] if model else None)
    keys = (
        "columns",
        "classes",
        "n_rows",
        "n_used",
        "sampled",
        "n_dropped",
        "dropped_rows_warning",
        "dropped_first",
        "excluded",
    )
    output = {
        "problem": prepared["problem"],
        "target": target,
        **{k: prepared[k] for k in keys},
        "predictors": list(prepared["X"].columns),
        **result,
    }
    return output, prepared


def _memory(info: dict, frame, prepared: dict) -> dict:
    """How the table was loaded and what the figures rest on. `loaded` is "full", or "sample" when the
    file would not fit in the share of free memory a run may use (estimate_mb against budget_mb, both
    estimates) and DuckDB drew the rows. class_counts: rows of each class in the file (original) and
    in the rows trained on (sample); None for a number."""
    counts = None
    if prepared["classes"]:
        original = info.get("original_classes") or {
            str(name): int(n)
            for name, n in frame[prepared["target"]].dropna().astype(str).value_counts().items()
        }
        used = np.bincount(prepared["y"], minlength=len(prepared["classes"]))
        counts = {
            "original": dict(sorted(original.items())),
            "sample": {name: int(n) for name, n in zip(prepared["classes"], used)},
        }
    return {
        "loaded": info["loaded"],
        "estimate_mb": info["estimate_mb"],
        "budget_mb": info["budget_mb"],
        "original_rows": info.get("original_rows") or len(frame),
        "sample_size": prepared["n_used"],
        "class_counts": counts,
    }


def _merged(*verdicts: dict) -> dict:
    checked = [name for v in verdicts for name in v["checked_values"]]
    differ = [d for v in verdicts for d in v["discrepancies"]]
    return {
        "status": "fail" if differ else "pass" if checked else "warn",
        "checked_values": checked,
        "discrepancies": differ,
    }


def _train(source: dict, target: str, features, task, model, history, kinds=None) -> MlOutput:
    frame, info = sampling.load(source, target, kinds, _load)
    output, prepared = _compute(frame, target, features, task, model, history)
    output["memory"] = _memory(info, frame, {**prepared, "target": target})
    found = learning_curve.curve(output["best"], output["problem"], prepared["X"], prepared["y"])
    output["learning_curve"] = found
    output["validation"] = _merged(
        verifier.verify_ml(frame, output),
        verify_learning_curve(prepared["X"], prepared["y"], output["problem"], found),
    )
    chart = model_charts.comparison_chart(output["models"], output["metric"])
    output["charts"] = [{**chart, "validation": verifier.verify_comparison_chart(output, chart)}]
    return output


def explain_model(args: MlInput) -> ExplainOutput:
    """Why the best model predicts what it does: its own feature importances and SHAP values, with
    the model's performance charts. The comparison is run again (same seeds, same answer)."""
    if "target" not in args:
        raise sandbox.ExecutionError(
            "There is no model to explain yet. Ask me to predict a column first."
        )
    return sandbox.run(
        _explain,
        _locate(args),
        args["target"],
        args.get("features"),
        args.get("task"),
        versions.history(args["dataset_id"]) if "dataset_id" in args else [],
        _kinds(args),
        timeout=ML_TIMEOUT,
    )["result"]


def _explain(source: dict, target: str, features, task, history, kinds=None) -> ExplainOutput:
    frame, info = sampling.load(source, target, kinds, _load)
    output, prepared = _compute(frame, target, features, task, None, history)
    output["memory"] = _memory(info, frame, {**prepared, "target": target})
    problem, classes, best = output["problem"], output["classes"], output["best"]
    X, y = prepared["X"], prepared["y"]
    model, Xtr, Xte, ytr, yte, guess = evaluator.fit_holdout(best, problem, X, y)
    output["importance"] = importance.importances(best, model, Xtr)
    sample = shap_explainer.sample(Xte)
    found = shap_explainer.explain(best, problem, model, Xtr, sample, len(classes))
    values, base = found["values"], found["base"]
    names = list(X.columns)
    labels = (
        [target] if problem == "regression" else classes[1:] if problem == "binary" else classes
    )
    idx = 0 if len(labels) == 1 else int(np.bincount(y).argmax())
    mean = np.abs(values).mean(axis=(0, 2))
    order = np.argsort(-mean, kind="stable")
    output["shap"] = {
        "method": (
            "TreeExplainer"
            if importance.family(best) in ("forest", "xgboost")
            else "LinearExplainer"
        ),
        "output": labels[idx],
        "base_value": float(base[idx]),
        "n_rows": len(sample),
        "mean_abs": [{"feature": names[i], "value": float(mean[i])} for i in order],
        "row": {
            "prediction": float(found["output"][0, idx]),
            "contributions": [
                {"feature": n, "value": float(v)} for n, v in zip(names, values[0, :, idx])
            ],
        },
    }
    ev = output["evaluation"]
    charts = [
        model_charts.importance_chart(
            output["importance"]["items"], output["importance"]["method"]
        ),
        model_charts.shap_bar_chart(output["shap"]["mean_abs"], labels[idx]),
        model_charts.shap_beeswarm_chart(
            list(order), names, values[:, :, idx], sample.to_numpy(), labels[idx]
        ),
        model_charts.shap_force_chart(
            names,
            values[0, :, idx],
            float(base[idx]),
            output["shap"]["row"]["prediction"],
            labels[idx],
        ),
    ]
    if problem == "regression":
        charts += [
            model_charts.actual_vs_predicted_chart(yte, guess),
            model_charts.residuals_chart(guess, yte - guess),
        ]
    else:
        charts.append(model_charts.confusion_chart(ev["confusion_matrix"], classes))
        if problem == "binary":
            charts.append(
                model_charts.roc_chart(yte, model.predict_proba(Xte)[:, 1], ev["roc_auc"])
            )
    charts.append(model_charts.comparison_chart(output["models"], output["metric"]))
    art = {"values": values, "base": base, "idx": idx, "charts": charts}
    ml = verifier.verify_ml(frame, output)
    ex, chart_verdicts = verifier.verify_explain(frame, output, art)
    output["validation"] = {
        "status": "fail" if ml["discrepancies"] or ex["discrepancies"] else "pass",
        "checked_values": ml["checked_values"] + ex["checked_values"],
        "discrepancies": ml["discrepancies"] + ex["discrepancies"],
    }
    output["charts"] = [{**c, "validation": v} for c, v in zip(charts, chart_verdicts)]
    return output


_TEXT = {"type": "string"}
SPECS = [
    _spec(
        "compare_models",
        "Predict one column from the others: trains logistic or linear regression, random forest and XGBoost, compares them and evaluates the best (target, features, task). Set task only if the user said classify or predict as a number.",
        ("target",),
        target=_TEXT,
        features=_NAMES,
        task={"type": ["string", "null"], "enum": ["classification", "regression", None]},
    ),
    _spec(
        "explain_model",
        "Explain the best model: which columns matter and why it predicts what it does. For 'explain the best model' after a prediction question; the target is remembered.",
        target=_TEXT,
        features=_NAMES,
        task={"type": ["string", "null"], "enum": ["classification", "regression", None]},
    ),
]
