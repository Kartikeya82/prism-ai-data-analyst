"""Model training and comparison. The interface was agreed before any computation was written.

The problem type (binary, multiclass, regression) is decided by rules from the target column; the
model menu is fixed (logistic or linear regression, random forest, XGBoost). A model supplies at most
the target and predictors it names. Nothing is saved: a model is refitted when needed.
"""

from typing import Literal, TypedDict

from backend.analytics.charts import model_charts
from backend.analytics.charts.plotly_charts import Chart
from backend.analytics.ml import comparator, trainer
from backend.analytics.validation import verifier
from backend.data import versions
from backend.execution import sandbox
from orchestration.tools.eda_tools import (
    _NAMES,
    SourceInput,
    ValidationResult,
    _load,
    _locate,
    _spec,
)
from orchestration.tools.regression_tools import Excluded, _derived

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
    )["result"]


def _train(source: dict, target: str, features, task, model, history) -> MlOutput:
    frame = _load(source)
    prepared = comparator.prepare(frame, target, features, _derived(frame, target, history), task)
    names = [model] if model else None
    if model and model not in (
        trainer.REGRESSORS if prepared["problem"] == "regression" else trainer.CLASSIFIERS
    ):
        raise ValueError(f"{model} does not fit a {prepared['problem']} problem.")
    result = comparator.compare(prepared, names)
    output = {
        "problem": prepared["problem"],
        "target": target,
        **{
            k: prepared[k]
            for k in (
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
        },
        "predictors": list(prepared["X"].columns),
        **result,
    }
    output["validation"] = verifier.verify_ml(frame, output)
    chart = model_charts.comparison_chart(output["models"], output["metric"])
    output["charts"] = [{**chart, "validation": verifier.verify_comparison_chart(output, chart)}]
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
]
