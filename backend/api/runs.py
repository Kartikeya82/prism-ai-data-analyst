"""The runs MLflow has recorded, for the comparison view. Read only."""

import json
import tempfile
from pathlib import Path

from fastapi import APIRouter, HTTPException

from orchestration.tracking import mlflow_logger as tracking

router = APIRouter(prefix="/runs", tags=["runs"])
MAX_COMPARED = 3


def _client():
    from mlflow import MlflowClient

    return MlflowClient(tracking_uri=tracking.uri(tracking.STORE))


def _describe(run) -> dict:
    tags = {k.removeprefix("prism."): v for k, v in run.data.tags.items() if k.startswith("prism.")}
    return {
        "id": run.info.run_id,
        "started": run.info.start_time,
        "params": dict(run.data.params),
        "metrics": dict(run.data.metrics),
        "tags": tags,
        "badges": _badges(tags),
    }


def _badges(tags: dict) -> list[str]:
    """What a person reads at a glance, taken from the run's tags."""
    badges = []
    if tags.get("validation") == "pass":
        badges.append("Validated")
    elif tags.get("validation"):
        badges.append(f"Check: {tags['validation']}")
    if tags.get("method"):
        badges.append(f"Method: {tags['method'].capitalize()}")
    if tags.get("planned_by"):
        badges.append("Planned by rules" if tags["planned_by"] == "rule" else "Planned by a model")
    return badges


def _experiment_ids() -> list[str]:
    found = _client().get_experiment_by_name(tracking.EXPERIMENT)
    return [found.experiment_id] if found else []


@router.get("")
def recent(limit: int = 50) -> dict:
    ids = _experiment_ids() if (tracking.STORE / "mlflow.db").exists() else []
    runs = (
        _client().search_runs(
            ids, order_by=["attributes.start_time DESC"], max_results=min(limit, 200)
        )
        if ids
        else []
    )
    return {"runs": [_describe(run) for run in runs], "not_saved": tracking.FAILED}


@router.get("/{run_id}/answer")
def stored_answer(run_id: str) -> dict:
    """What the run itself kept of the answer: for runs whose chat has been deleted."""
    try:
        with tempfile.TemporaryDirectory() as folder:
            path = _client().download_artifacts(run_id, "answer.json", folder)
            return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - an unknown id, or a run with nothing stored
        raise HTTPException(404, "That run kept no answer.") from None


@router.get("/compare")
def compare(ids: str) -> dict:
    wanted = [i for i in ids.split(",") if i][:MAX_COMPARED]
    if len(wanted) < 2:
        raise HTTPException(422, "Pick two or three runs to compare.")
    client = _client()
    try:
        runs = [_describe(client.get_run(i)) for i in wanted]
    except Exception:  # noqa: BLE001 - an unknown id
        raise HTTPException(404, "One of those runs was not found.") from None
    names = sorted({k for run in runs for k in run["metrics"]})
    differing = [n for n in names if len({run["metrics"].get(n) for run in runs}) > 1]
    return {"runs": runs, "metrics": names, "differing": differing}
