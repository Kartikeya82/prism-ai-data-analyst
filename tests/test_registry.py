from typing import is_typeddict

import pytest

from orchestration.tools.registry import TOOLS, register


def test_five_tools_registered():
    assert set(TOOLS) == {
        "run_sql_query",
        "describe_dataset",
        "detect_outliers",
        "compute_correlation",
        "analyse_categorical",
    }


@pytest.mark.parametrize("name", list(TOOLS))
def test_tool_satisfies_interface(name):
    tool = TOOLS[name]
    assert tool.name == name
    assert tool.description
    assert is_typeddict(tool.input_schema)
    assert is_typeddict(tool.output_schema)


@pytest.mark.parametrize("name", ["compute_correlation", "analyse_categorical"])
def test_unbuilt_tool_says_so(name):
    with pytest.raises(NotImplementedError):
        TOOLS[name].fn({})


def test_duplicate_name_rejected():
    with pytest.raises(ValueError):
        register(TOOLS["run_sql_query"])
