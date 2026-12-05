"""The tool catalogue. The orchestrator may only call tools registered here."""

from dataclasses import dataclass
from typing import Callable, TypedDict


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


class SqlQueryInput(TypedDict):
    query: str
    dataset_id: str


class SqlQueryOutput(TypedDict):
    rows: list
    columns: list
    row_count: int


# The EDA schemas below are provisional until the interface is designed in Week 6.
class DatasetInput(TypedDict):
    dataset_id: str


class ColumnsInput(TypedDict):
    dataset_id: str
    columns: list


class ResultOutput(TypedDict):
    result: dict


def _not_implemented(args: dict) -> dict:
    raise NotImplementedError


for _name, _description, _input, _output in [
    ("run_sql_query", "Run a SQL query on a dataset.", SqlQueryInput, SqlQueryOutput),
    ("describe_dataset", "Descriptive statistics per column.", DatasetInput, ResultOutput),
    ("detect_outliers", "Find outliers in numeric columns.", ColumnsInput, ResultOutput),
    ("compute_correlation", "Correlation between two columns.", ColumnsInput, ResultOutput),
    ("analyse_categorical", "Value counts for categorical columns.", ColumnsInput, ResultOutput),
]:
    register(Tool(_name, _description, _input, _output, _not_implemented))
