"""The tool catalogue. The orchestrator may only call tools registered here."""

from dataclasses import dataclass
from typing import Callable, TypedDict

from orchestration.tools.eda_tools import (
    DescribeDatasetOutput,
    DetectOutliersInput,
    DetectOutliersOutput,
    SourceInput,
    describe_dataset,
    detect_outliers,
)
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


# The schemas below are provisional until their tools are designed in Week 7.
class ColumnsInput(TypedDict):
    dataset_id: str
    columns: list


class ResultOutput(TypedDict):
    result: dict


def _not_implemented(args: dict) -> dict:
    raise NotImplementedError


register(
    Tool(
        "run_sql_query",
        "Run a SQL query on a dataset.",
        SqlQueryInput,
        SqlQueryOutput,
        run_sql_query,
    )
)

register(
    Tool(
        "describe_dataset",
        "Descriptive statistics per column.",
        SourceInput,
        DescribeDatasetOutput,
        describe_dataset,
    )
)
register(
    Tool(
        "detect_outliers",
        "Find outliers in numeric columns.",
        DetectOutliersInput,
        DetectOutliersOutput,
        detect_outliers,
    )
)

for _name, _description, _input, _output in [
    ("compute_correlation", "Correlation between two columns.", ColumnsInput, ResultOutput),
    ("analyse_categorical", "Value counts for categorical columns.", ColumnsInput, ResultOutput),
]:
    register(Tool(_name, _description, _input, _output, _not_implemented))
