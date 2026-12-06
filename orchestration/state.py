"""What flows through the orchestration graph."""

from typing import TypedDict

from backend.data.schema import DatasetSchema


class OrchestrationState(TypedDict, total=False):
    source: dict  # {"dataset_id"} or {"database", "table"}; never sent to a model
    dataset_schema: DatasetSchema
    question: str
    conversation_history: list[dict]  # [{"question": str, "sql": str}]
    intent: str
    current_plan: dict  # {"tool": str, "arguments": {"query": str}}
    execution_results: dict  # {"query", "columns", "rows", "row_count"} or {"query", "error"}
    validated_outputs: dict  # {"status": "pass" | "warn" | "fail", "note": str}
    response: dict
