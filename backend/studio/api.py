"""The Studio API, mounted at /api/studio. Every response names the dataset version and the engine."""

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from backend.data import registry
from backend.engines import strategy
from backend.execution.sandbox import ExecutionError
from backend.studio import compat, runner, semantics, starter
from backend.studio import state as states
from backend.studio import store
from backend.studio.spec import SpecError, parse

router = APIRouter(prefix="/api/studio", tags=["studio"])


def _refuse(status: int, reasons: list[str]) -> JSONResponse:
    """`detail` is one sentence for the page to show; `reasons` are the separate sentences."""
    return JSONResponse({"detail": " ".join(reasons), "reasons": reasons}, status_code=status)


def _dataset(dataset_id: str) -> dict:
    record = registry.get(dataset_id)
    if record is None:
        raise HTTPException(404, "That dataset is not in Prism.")
    return record


def _engine(dataset_id: str) -> str:
    try:
        return strategy.pick("run_sql_query", {"dataset_id": dataset_id}).label
    except ExecutionError as error:
        raise HTTPException(409, str(error)) from None


def _dashboard(dashboard_id: str) -> dict:
    found = store.load(dashboard_id)
    if found is None:
        raise HTTPException(404, "That dashboard does not exist.")
    return found


def _view(found: dict) -> dict:
    record = _dataset(found["dataset_id"])
    return {
        "id": found["id"],
        "spec": found["spec"],
        "compatibility": compat.check(parse(found["spec"]), record["schema"]["columns"]),
        "dataset_version": registry.version_id(record),
        "engine": _engine(found["dataset_id"]),
    }


@router.post("/dashboards", status_code=201)
def create(body: dict):
    """body: {"dataset_id"}. Starts from the smallest useful dashboard for the dataset."""
    record = _dataset(body.get("dataset_id", ""))
    dataset = {
        "dataset_id": record["id"],
        "version": registry.version_id(record),
        "columns": [{"name": c["name"], "type": c["type"]} for c in record["schema"]["columns"]],
    }
    spec = starter.minimal(dataset)
    return _view({"id": store.create(record["id"], spec), "dataset_id": record["id"], "spec": spec})


@router.get("/dashboards/{dashboard_id}")
def load(dashboard_id: str):
    return _view(_dashboard(dashboard_id))


@router.put("/dashboards/{dashboard_id}")
def save(dashboard_id: str, body: dict):
    found = _dashboard(dashboard_id)
    try:
        spec = parse(body)
    except SpecError as error:
        return _refuse(422, error.reasons)
    if spec.dataset.dataset_id != found["dataset_id"]:
        return _refuse(422, ["A dashboard cannot be moved to a different dataset."])
    store.save(dashboard_id, spec.model_dump(mode="json"))
    return _view(_dashboard(dashboard_id))


@router.post("/dashboards/{dashboard_id}/run")
def run(dashboard_id: str, body: dict | None = None):
    found = _dashboard(dashboard_id)
    record = _dataset(found["dataset_id"])
    spec = parse(found["spec"])
    fit = compat.check(spec, record["schema"]["columns"])
    if fit["state"] == "Broken":
        gone = ", ".join(f"'{n}'" for n in [*fit["missing"], *fit["retyped"]])
        return _refuse(
            409,
            [f"The data no longer has what this dashboard uses ({gone}); map those fields first."],
        )
    try:
        state = states.parse(spec, (body or {}).get("state", {}))
    except states.StateError as error:
        return _refuse(422, error.reasons)
    version, engine = registry.version_id(record), _engine(found["dataset_id"])
    run_id = runner.start(spec, state, {"dataset_id": found["dataset_id"]}, version, engine)
    return {"run_id": run_id, "dataset_version": version, "engine": engine}


@router.get("/runs/{run_id}")
def results(run_id: str):
    found = runner.RUNS.get(run_id)
    if found is None:
        raise HTTPException(404, "That run does not exist.")
    return found


@router.get("/dashboards/{dashboard_id}/filters/{filter_id}/options")
def filter_options(dashboard_id: str, filter_id: str):
    """What the filter bar offers for a filter: category values (at most 500), or the date range."""
    found = _dashboard(dashboard_id)
    spec = parse(found["spec"])
    filter_ = next((f for f in spec.filters if f.id == filter_id), None)
    if filter_ is None:
        raise HTTPException(404, "That dashboard has no such filter.")
    try:
        output = strategy.run(
            "run_sql_query",
            {"query": semantics.options_sql(spec, filter_)},
            {"dataset_id": found["dataset_id"]},
        )[0]
    except ExecutionError as error:
        raise HTTPException(409, str(error)) from None
    if filter_.kind == "date":
        first, last = output["rows"][0]
        return {"min": first, "max": last}
    values = [row[0] for row in output["rows"]]
    cut = len(values) > semantics.OPTIONS_LIMIT
    return {"values": values[: semantics.OPTIONS_LIMIT], "truncated": cut}
