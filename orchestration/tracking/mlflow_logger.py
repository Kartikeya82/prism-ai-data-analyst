"""Records every answered question as an MLflow run in a local store (`.prism/mlflow`: a SQLite file
and a folder of artefacts; MLflow's file store is in maintenance mode, so SQLite is used).

Nothing leaves the machine: MLflow telemetry is switched off and there is no server to log. Logging
runs on one background thread and never raises into an answer; a failure is written to the log.
"""

import json
import logging
import os
import re
import tempfile
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

from backend.db import sqlite
from orchestration.llm.provider import provider_for

os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")
os.environ.setdefault("DO_NOT_TRACK", "1")
os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

STORE = sqlite.STORE / "mlflow"
ENABLED = True
FAILED = 0  # runs that could not be saved since the backend started
EXPERIMENT = "prism"
STREAM_EXPERIMENT = "prism-stream"
MAX_CORRELATIONS = 20
MAX_PLOTS = 6  # each PNG takes about 3 seconds, so a full EDA keeps its first few
EXPORT_TIMEOUT = 30  # kaleido now and then never returns, which would stop all later runs
log = logging.getLogger("prism.tracking")
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mlflow")


def submit(final: dict) -> None:
    """Hand a finished run to the background thread and return at once."""
    if ENABLED:
        _worker.submit(_safely, final)


def _safely(final: dict) -> None:
    try:
        record(final)
    except Exception:  # noqa: BLE001 - tracking must never break an answer
        global FAILED
        FAILED += 1
        log.warning("MLflow logging failed", exc_info=True)


def _source_id(source: dict) -> str:
    if "dataset_id" in source:
        return str(source["dataset_id"])
    return f"{Path(str(source.get('database', ''))).name}:{source.get('table', '')}"


def _tiers(final: dict) -> str:
    """The models that really worked on this answer: "none" when rules did everything."""
    used = []
    if final["current_plan"].get("planned_by") == "model":
        used.append(f"tier2:{provider_for('light')[0]}")
    if final["response"].get("finding_by_model"):
        used.append(f"tier3:{provider_for('reasoning')[0]}")
    return ", ".join(used) or "none"


def _key(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_\-. /]", "_", text)


def _correlations(output: dict) -> dict[str, float]:
    if "pairs" in output:
        pairs = output["pairs"]
    elif "r" in output:
        pairs = [output]
    else:
        pairs = (output.get("correlation") or {}).get("pairs", [])
    found = {_key(f"r_{p['x']}__{p['y']}"): float(p["r"]) for p in pairs if p.get("r") is not None}
    strongest = sorted(found, key=lambda k: -abs(found[k]))[:MAX_CORRELATIONS]
    return {k: found[k] for k in strongest}


def _fields(final: dict) -> tuple[dict, dict, dict]:
    """(parameters, metrics, tags), from the finished state."""
    response, plan = final["response"], final["current_plan"]
    schema, results = final["dataset_schema"], final.get("execution_results", {})
    output = results.get("output") or {}
    cells = schema["row_count"] * max(len(schema["columns"]), 1)
    nulls = sum(c["null_count"] for c in schema["columns"])
    metrics = {
        "row_count": float(schema["row_count"]),
        "null_pct": 100 * nulls / cells if cells else 0.0,
    }
    if (response.get("result") or {}).get("row_count") is not None:
        metrics["result_rows"] = float(response["result"]["row_count"])
    metrics.update(_correlations(output))
    params = {
        "dataset_id": _source_id(final["source"]),
        "query": final["question"][:500],
        "llm_tier": _tiers(final),
        "engine": (response.get("engine") or {}).get("name", "pandas"),
    }
    tags = {
        "tool": response["tool"],
        "method": (
            "duckdb_sql" if response["tool"] == "run_sql_query" else str(output.get("method", ""))
        ),
        "validation": response["validation"],
        "planned_by": plan.get("planned_by", ""),
        "answer_id": final.get("answer_id", ""),
    }
    return params, metrics, tags


def _charts(response: dict) -> list[dict]:
    """The answer's charts; a full EDA keeps them inside its sections."""
    return response.get("charts") or [
        chart for section in response.get("sections") or [] for chart in section["charts"]
    ]


def _export(figure: dict) -> bytes:
    import plotly.io

    done: Future = Future()

    def draw() -> None:
        try:
            done.set_result(plotly.io.to_image(figure, format="png"))
        except BaseException as error:  # noqa: BLE001 - handed to the caller below
            done.set_exception(error)

    threading.Thread(target=draw, daemon=True).start()
    try:
        return done.result(timeout=EXPORT_TIMEOUT)
    except TimeoutError:
        raise TimeoutError(f"chart export did not finish in {EXPORT_TIMEOUT} s") from None


def uri(store: Path) -> str:
    """The SQLite database that holds the runs: `mlflow ui --backend-store-uri` takes this."""
    return f"sqlite:///{(Path(store) / 'mlflow.db').resolve().as_posix()}"


def _experiment(client, store: Path, name: str) -> str:
    found = client.get_experiment_by_name(name)
    if found:
        return found.experiment_id
    return client.create_experiment(name, (store / "artifacts").resolve().as_uri())


def record_batch(line: dict, store: Path | None = None) -> str:
    """One micro-batch of the stream, as a run in its own experiment."""
    from mlflow import MlflowClient

    store = Path(store or STORE)
    store.mkdir(parents=True, exist_ok=True)
    client = MlflowClient(tracking_uri=uri(store))
    run = client.create_run(
        _experiment(client, store, STREAM_EXPERIMENT),
        tags={
            "mlflow.runName": f"batch {line['batch_id']}",
            "prism.batch_id": str(line["batch_id"]),
            "prism.schema_drift": str(line["schema_drift"]).lower(),
            "prism.new_fields": ",".join(line["new_fields"]),
        },
    )
    run_id = run.info.run_id
    client.log_metric(run_id, "row_count", float(line["rows"]))
    if line.get("latency_s") is not None:
        client.log_metric(run_id, "latency_s", float(line["latency_s"]))
    client.set_terminated(run_id)
    return run_id


def record(final: dict, store: Path | None = None) -> str:
    """Write one run, with its plots, and return its id."""
    from mlflow import MlflowClient

    params, metrics, tags = _fields(final)
    store = Path(store or STORE)
    store.mkdir(parents=True, exist_ok=True)
    client = MlflowClient(tracking_uri=uri(store))
    experiment = _experiment(client, store, EXPERIMENT)
    run = client.create_run(
        experiment,
        tags={
            **{f"prism.{k}": v for k, v in tags.items()},
            "mlflow.runName": params["query"][:80],  # the page lists runs by name
        },
    )
    run_id = run.info.run_id
    for name, value in params.items():
        client.log_param(run_id, name, value)
    for name, value in metrics.items():
        client.log_metric(run_id, name, value)
    response = final["response"]
    formats = set()
    with tempfile.TemporaryDirectory() as folder:
        charts = _charts(response)
        if len(charts) > MAX_PLOTS:
            client.set_tag(run_id, "prism.plots_skipped", str(len(charts) - MAX_PLOTS))
        for number, chart in enumerate(charts[:MAX_PLOTS], 1):
            stem = f"{number}_{_key(chart['kind'])}"
            try:
                path = Path(folder, f"{stem}.png")
                path.write_bytes(_export(chart["figure"]))
                formats.add("png")
            except Exception as error:  # noqa: BLE001 - kaleido needs Chrome or Edge
                path = Path(folder, f"{stem}.json")
                path.write_text(json.dumps(chart["figure"]), encoding="utf-8")
                formats.add("plotly_json")
                client.set_tag(run_id, "prism.export_warning", str(error)[:250])
            client.log_artifact(run_id, str(path), "plots")
        answer = Path(folder, "answer.json")
        answer.write_text(
            json.dumps(
                {
                    k: response.get(k)
                    for k in ("finding", "method_citation", "code", "validation", "validation_note")
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        client.log_artifact(run_id, str(answer))
    client.set_tag(run_id, "prism.plot_format", "+".join(sorted(formats)) or "none")
    client.set_terminated(run_id)
    return run_id
