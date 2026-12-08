from typing import is_typeddict

import pytest

from orchestration.tools.registry import TOOLS, register


def test_tools_registered():
    assert set(TOOLS) == {
        "run_sql_query",
        "describe_dataset",
        "detect_outliers",
        "compute_correlation",
        "compute_correlation_matrix",
        "analyse_distribution",
        "analyse_categorical",
        "run_full_eda",
        "run_hypothesis_test",
        "run_regression",
        "compare_models",
        "explain_model",
        "train_classifier",
        "train_regressor",
        "detect_issues",
        "propose_cleaning_plan",
        "encode_categorical",
        "scale_numeric",
        "create_features",
        "cluster_data",
        "detect_time_series",
        "forecast_values",
        "test_stationarity",
        "test_autocorrelation",
        "test_trend",
    }


@pytest.mark.parametrize("name", list(TOOLS))
def test_tool_satisfies_interface(name):
    tool = TOOLS[name]
    assert tool.name == name
    assert tool.description
    assert is_typeddict(tool.input_schema)
    assert is_typeddict(tool.output_schema)


def test_duplicate_name_rejected():
    with pytest.raises(ValueError):
        register(TOOLS["run_sql_query"])
