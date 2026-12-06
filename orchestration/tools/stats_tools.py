"""Statistical tests. The interface was agreed before any computation was written.

Which test runs is decided by rules in code, from the column types and the assumption checks:
a model supplies at most the column names, never a test. Every result carries its p-value, an
effect size and the sample size, and is recomputed with scipy.stats by an independent verifier.
"""

from typing import Literal, TypedDict

from backend.analytics.charts.plotly_charts import Chart
from backend.analytics.charts.selector import charts_for
from backend.analytics.stats import hypothesis
from backend.analytics.validation import verifier
from backend.execution import sandbox
from orchestration.tools.eda_tools import (
    NormalityResult,
    SourceInput,
    ValidationResult,
    _load,
    _locate,
    _spec,
)

TestName = Literal["student", "welch", "mann_whitney", "anova", "kruskal", "chi_squared"]


class HypothesisInput(SourceInput, total=False):
    """Name a numeric `value` and a categorical or yes/no `group` to compare, or two categorical
    columns `a` and `b` to test for an association."""

    value: str
    group: str
    a: str
    b: str


class EffectSize(TypedDict):
    name: str  # Cohen's d, rank-biserial r, eta squared, epsilon squared or Cramér's V
    value: float
    magnitude: Literal["negligible", "small", "medium", "large"]


class GroupSummary(TypedDict):
    name: str
    n: int
    mean: float
    median: float


class LeveneResult(TypedDict):
    statistic: float
    p_value: float
    equal_variance: bool  # p >= 0.05


class Contingency(TypedDict):
    rows: list[str]
    columns: list[str]
    observed: list[list[int]]


class HypothesisOutput(TypedDict):
    """test: student (equal variances), welch (unequal) or mann_whitney for two groups; anova or
    kruskal for three to 30; chi_squared for two categorical columns. Groups with fewer than 3
    values are left out (dropped_groups). p_value is two-sided; the chi-squared test has no Yates
    correction. df is a number, a pair for ANOVA, or None for Mann-Whitney. n_total counts the rows
    used. normality and Levene are scipy-only for normality (not cross-checked); everything else is
    recomputed with scipy.stats to within 1e-6."""

    test: TestName
    test_name: str
    statistic: float
    p_value: float
    df: float | int | list[int] | None
    effect_size: EffectSize
    n_total: int
    groups: list[GroupSummary]
    dropped_groups: list[str]
    assumptions: dict | None  # {"normality": {group: NormalityResult}, "levene": LeveneResult}
    expected_below_5: int | None  # chi-squared only: cells whose expected count is under 5
    contingency: Contingency | None
    alpha: float
    significant: bool
    validation: ValidationResult
    charts: list[Chart]  # boxes by group, or the table of counts


def run_hypothesis_test(args: HypothesisInput) -> HypothesisOutput:
    """Compares groups or tests an association, choosing the test by rule."""
    return sandbox.run(
        _test,
        _locate(args),
        (args.get("value"), args.get("group"), args.get("a"), args.get("b")),
    )["result"]


def _test(source: dict, arguments: tuple) -> dict:
    # Columns that an encoding step split into yes/no columns are put back first.
    frame = hypothesis.restore_groups(_load(source), list(arguments[1:]))
    output = hypothesis.run_hypothesis_test(frame, *arguments)
    return {
        **output,
        "validation": verifier.verify_hypothesis(frame, output),
        "charts": charts_for("run_hypothesis_test", frame, output),
    }


_TEXT = {"type": "string"}
SPECS = [
    _spec(
        "run_hypothesis_test",
        "Test whether a numeric column differs between the groups of a categorical column (value, group), or whether two categorical columns are associated (a, b).",
        value=_TEXT,
        group=_TEXT,
        a=_TEXT,
        b=_TEXT,
    ),
]
