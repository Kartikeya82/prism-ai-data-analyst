"""The tool catalogue. The orchestrator may only call tools registered here."""

from dataclasses import dataclass
from typing import Callable

from orchestration.tools import cleaning_tools as cleaning
from orchestration.tools import cluster_tools as cluster
from orchestration.tools import eda_tools as eda
from orchestration.tools import ml_tools as ml
from orchestration.tools import regression_tools as regression
from orchestration.tools import stats_tools as stats
from orchestration.tools import time_series as series
from orchestration.tools import transform_tools as transform
from orchestration.tools.sql_tool import SqlQueryInput, SqlQueryOutput, run_sql_query


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    input_schema: type  # a TypedDict
    output_schema: type  # a TypedDict
    fn: Callable[[dict], dict]


TOOLS: dict[str, Tool] = {}


def register(tool: Tool) -> None:
    if tool.name in TOOLS:
        raise ValueError(f"tool already registered: {tool.name}")
    TOOLS[tool.name] = tool


register(
    Tool(
        "run_sql_query",
        "Run a SQL query on a dataset.",
        SqlQueryInput,
        SqlQueryOutput,
        run_sql_query,
    )
)

for _tool in [
    Tool(
        "run_full_eda",
        "Full exploratory report.",
        eda.FullEdaInput,
        eda.EdaReport,
        eda.run_full_eda,
    ),
    Tool(
        "describe_dataset",
        "Descriptive statistics per column.",
        eda.SourceInput,
        eda.DescribeDatasetOutput,
        eda.describe_dataset,
    ),
    Tool(
        "detect_outliers",
        "Find outliers in numeric columns.",
        eda.DetectOutliersInput,
        eda.DetectOutliersOutput,
        eda.detect_outliers,
    ),
    Tool(
        "compute_correlation",
        "Correlation between two columns.",
        eda.CorrelationInput,
        eda.CorrelationOutput,
        eda.compute_correlation,
    ),
    Tool(
        "compute_correlation_matrix",
        "Correlation between all numeric columns.",
        eda.CorrelationMatrixInput,
        eda.CorrelationMatrixOutput,
        eda.compute_correlation_matrix,
    ),
    Tool(
        "analyse_distribution",
        "Shape of one numeric column.",
        eda.DistributionInput,
        eda.DistributionOutput,
        eda.analyse_distribution,
    ),
    Tool(
        "analyse_categorical",
        "Value counts for categorical columns.",
        eda.CategoricalInput,
        eda.CategoricalOutput,
        eda.analyse_categorical,
    ),
]:
    register(_tool)

for _tool in [
    Tool(
        "detect_issues",
        "Data quality issues.",
        eda.SourceInput,
        cleaning.DetectIssuesOutput,
        cleaning.detect_issues,
    ),
    Tool(
        "propose_cleaning_plan",
        "A cleaning plan to approve.",
        eda.SourceInput,
        cleaning.CleaningPlanOutput,
        cleaning.propose_cleaning_plan,
    ),
]:
    register(_tool)

for _tool in [
    Tool(
        "encode_categorical",
        "Encode text columns as numbers.",
        transform.EncodeInput,
        transform.TransformPlanOutput,
        transform.encode_categorical,
    ),
    Tool(
        "scale_numeric",
        "Scale numeric columns.",
        transform.ScaleInput,
        transform.TransformPlanOutput,
        transform.scale_numeric,
    ),
    Tool(
        "create_features",
        "Add date parts, logs, squares and interactions.",
        transform.FeaturesInput,
        transform.TransformPlanOutput,
        transform.create_features,
    ),
]:
    register(_tool)

register(
    Tool(
        "run_hypothesis_test",
        "Compare groups or test an association.",
        stats.HypothesisInput,
        stats.HypothesisOutput,
        stats.run_hypothesis_test,
    )
)

register(
    Tool(
        "run_regression",
        "Explain or predict one column from the others.",
        regression.RegressionInput,
        regression.RegressionOutput,
        regression.run_regression,
    )
)

for _tool in [
    Tool(
        "compare_models",
        "Train and compare the model menu on one target column.",
        ml.MlInput,
        ml.MlOutput,
        ml.compare_models,
    ),
    Tool(
        "explain_model",
        "Feature importance and SHAP for the best model.",
        ml.MlInput,
        ml.ExplainOutput,
        ml.explain_model,
    ),
    Tool(
        "train_classifier",
        "Cross-validate one classifier of the menu.",
        ml.MlInput,
        ml.MlOutput,
        ml.train_classifier,
    ),
    Tool(
        "train_regressor",
        "Cross-validate one regressor of the menu.",
        ml.MlInput,
        ml.MlOutput,
        ml.train_regressor,
    ),
]:
    register(_tool)

register(
    Tool(
        "cluster_data",
        "Group similar rows with k-means; k is chosen by silhouette.",
        cluster.ClusterInput,
        cluster.ClusterOutput,
        cluster.cluster_data,
    )
)

for _name, _input, _output in [
    ("detect_time_series", series.SeriesInput, series.SeriesOutput),
    ("forecast_values", series.ForecastInput, series.ForecastOutput),
    ("test_stationarity", series.SeriesInput, series.StationarityOutput),
    ("test_autocorrelation", series.SeriesInput, series.AutocorrelationOutput),
    ("test_trend", series.SeriesInput, series.TrendOutput),
]:
    _fn = getattr(series, _name)
    register(Tool(_name, _fn.__doc__.split("\n")[0], _input, _output, _fn))
