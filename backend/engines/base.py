"""The interface every execution engine implements (Implementation Plan v4, Stage 1).

`dataset` is the source dict the API builds: `{"dataset_id": ...}`, or a database file and a table.
`options` is the tool's arguments plus `"tool"`, the registered tool name. An engine runs the
tools it declares in `get_capabilities()`; the strategy picks the engine, never the caller.
"""

from abc import ABC, abstractmethod
from typing import Any

OPERATIONS = ("profile", "execute_sql", "transform", "train_model")


class ExecutionEngine(ABC):
    name: str

    @property
    def label(self) -> str:
        """The name shown to people."""
        return self.name

    @abstractmethod
    def profile(self, dataset: dict, options: dict) -> dict:
        """Describe or test the data: statistics, correlations, hypothesis and time series tests."""

    @abstractmethod
    def execute_sql(self, query: str, dataset: dict) -> dict:
        """Run one query. Only the supported subset of SQL; there is no translation between engines."""

    @abstractmethod
    def transform(self, dataset: dict, operations: dict) -> dict:
        """Propose data preparation steps (cleaning, encoding, scaling, features)."""

    @abstractmethod
    def train_model(self, dataset: dict, config: dict) -> dict:
        """Fit, compare or explain models, including clustering and forecasting."""

    @abstractmethod
    def get_capabilities(self) -> dict[str, Any]:
        """`{"engine": name, "operations": {operation: frozenset(tool names)}}`."""


def run_tool(tool: str, arguments: dict, dataset: dict) -> dict:
    """Call a registered tool. The registry is imported here, as tools may import engines later."""
    from orchestration.tools.registry import TOOLS

    return TOOLS[tool].fn({**arguments, **dataset})
