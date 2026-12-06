"""Linear and logistic regression. The interface was agreed before any computation was written.

A rule chooses the kind from the type of the target (numeric: linear; yes/no or two-valued text:
logistic). A model supplies at most the target and the predictors it names, never a method. The
coefficients are recomputed by an independent verifier. Figures of a logistic fit are in-sample.
"""

from typing import TypedDict

from backend.analytics.charts import model_charts
from backend.analytics.charts.plotly_charts import Chart
from backend.analytics.stats import regression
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


class RegressionInput(SourceInput, total=False):
    """`target` is the column to explain; `features` the columns to use (all usable ones if absent).
    `history` is the server's own list of earlier steps, never the model's."""

    target: str
    features: list[str] | None
    history: list[dict]


class Coefficient(TypedDict, total=False):
    name: str  # "const" is the intercept
    coef: float
    se: float  # linear only
    t: float  # linear only
    p: float  # linear only
    odds_ratio: float  # logistic only


class Vif(TypedDict):
    name: str
    vif: float | None  # None where infinite
    high: bool  # above 10 or infinite


class Excluded(TypedDict):
    column: str
    reason: str


class RegressionOutput(TypedDict, total=False):
    """kind: linear (OLS, statsmodels) or logistic (unpenalised, scikit-learn). Rows with a gap are
    dropped (n_dropped) and nothing is filled in. Logistic: classes[1] is the one predicted;
    accuracy, roc_auc, confusion_matrix and report are on the rows used to fit (in_sample).
    Linear: r2, adj_r2 and durbin_watson. Verified within 1e-6 (logistic coefficients 1e-4)."""

    kind: str
    target: str
    columns: list[str]  # the columns chosen, before one-hot
    predictors: list[str]
    n_used: int
    n_dropped: int
    dropped_rows_warning: str | None
    dropped_first: list[str]
    excluded: list[Excluded]
    coefficients: list[Coefficient]
    vif: list[Vif]
    r2: float
    adj_r2: float
    durbin_watson: float
    classes: list[str]
    accuracy: float
    roc_auc: float
    confusion_matrix: list[list[int]]
    report: list[dict]
    in_sample: bool
    validation: ValidationResult
    charts: list[Chart]  # linear: residuals, Q-Q, spread


def run_regression(args: RegressionInput) -> RegressionOutput:
    """Explains one column by the others."""
    return sandbox.run(
        _regress,
        _locate(args),
        args["target"],
        args.get("features"),
        versions.history(args["dataset_id"]) if "dataset_id" in args else [],
    )["result"]


def _derived(frame, target: str, history: list[dict]) -> frozenset:
    """Columns that an earlier step made from the target: leaving them in would answer the question
    with itself."""
    found = set()
    for version in history:
        for step in version["steps"]:
            if target in (step["column"], step["parameters"].get("other")):
                if "new_column" in step["parameters"]:
                    found.add(step["parameters"]["new_column"])
                if step["kind"] in ("one_hot", "log", "squared", "standard", "minmax"):
                    found.update(c for c in frame.columns if c.startswith(f"{target}_"))
    return frozenset(found & set(frame.columns) - {target})


def _regress(source: dict, target: str, features, history: list[dict]) -> RegressionOutput:
    frame = _load(source)
    derived = _derived(frame, target, history)
    if target in frame.columns and regression.column_type(frame[target]) == "numeric":
        out, X, _, fitted, resid = regression.linear_regression(frame, target, features, derived)
        out["validation"] = verifier.verify_linear(frame, out)
        charts = model_charts.linear_charts(fitted, resid, X.shape[1])
        out["charts"] = [
            {**c, "validation": verifier.verify_model_chart(frame, out, c)} for c in charts
        ]
    else:
        out, *_ = regression.logistic_regression(frame, target, features, derived)
        out["validation"] = verifier.verify_logistic(frame, out)
        out["charts"] = []
    return out


_TEXT = {"type": "string"}
SPECS = [
    _spec(
        "run_regression",
        "Which columns explain or predict one column: linear regression for a number, logistic for a yes/no or two-valued column (target, features).",
        ("target",),
        target=_TEXT,
        features=_NAMES,
    ),
]
