"""Pandas, numpy, scipy and scikit-learn: the engine behind every tool except SQL."""

from backend.engines.base import ExecutionEngine, run_tool
from backend.execution.sandbox import ExecutionError

PROFILE = frozenset(
    {
        "run_full_eda",
        "describe_dataset",
        "detect_outliers",
        "compute_correlation",
        "compute_correlation_matrix",
        "analyse_distribution",
        "analyse_categorical",
        "detect_issues",
        "run_hypothesis_test",
        "detect_time_series",
        "test_stationarity",
        "test_autocorrelation",
        "test_trend",
    }
)
TRANSFORM = frozenset(
    {"propose_cleaning_plan", "encode_categorical", "scale_numeric", "create_features"}
)
TRAIN = frozenset(
    {
        "compare_models",
        "train_classifier",
        "train_regressor",
        "explain_model",
        "run_regression",
        "cluster_data",
        "forecast_values",
    }
)


class PandasEngine(ExecutionEngine):
    name = "pandas"

    def _run(self, allowed: frozenset, dataset: dict, options: dict) -> dict:
        tool = options["tool"]
        if tool not in allowed:
            raise ExecutionError(f"The {self.name} engine does not run {tool} this way.")
        return run_tool(tool, {k: v for k, v in options.items() if k != "tool"}, dataset)

    def profile(self, dataset: dict, options: dict) -> dict:
        return self._run(PROFILE, dataset, options)

    def execute_sql(self, query: str, dataset: dict) -> dict:
        raise ExecutionError("SQL runs on the DuckDB engine.")

    def transform(self, dataset: dict, operations: dict) -> dict:
        return self._run(TRANSFORM, dataset, operations)

    def train_model(self, dataset: dict, config: dict) -> dict:
        return self._run(TRAIN, dataset, config)

    def get_capabilities(self) -> dict:
        return {
            "engine": self.name,
            "operations": {"profile": PROFILE, "transform": TRANSFORM, "train_model": TRAIN},
        }
