"""What flows through the orchestration graph."""

from typing import TypedDict

from backend.data.schema import DatasetSchema


class OrchestrationState(TypedDict, total=False):
    source: dict  # {"dataset_id"} or {"database", "table"}; never sent to a model
    dataset_schema: DatasetSchema
    question: str
    engine: str  # "auto" or "spark" (the person asked for Spark)
    answer_id: str  # recorded on the MLflow run, so a run can reopen its answer
    conversation_history: list[dict]  # [{"question": str, "tool": str, "arguments": dict}]
    intent: dict  # {"outlier_method": "iqr" | "zscore"}
    current_plan: dict  # {"tool": str, "arguments": dict}
    execution_results: dict  # {"columns", "rows", "row_count"} (and "output", "more") or {"error"}
    validated_outputs: dict  # {"status": "pass" | "warn" | "fail", "note": str, "checks"}
    response: dict
