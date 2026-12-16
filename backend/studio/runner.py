"""Running a dashboard: each tile becomes a query, goes to the engine, and comes back with its checks.

A run is a background thread that fills in tiles as they finish; the page polls GET /runs/{id}.
Week 1 runs the tiles one after another. Planning, concurrency limits and cancellation are Week 4.
"""

import threading
from collections import OrderedDict
from uuid import uuid4

from backend.data.duckdb_runner import UnsafeQuery
from backend.engines import strategy
from backend.execution.sandbox import ExecutionError
from backend.studio import invariants, semantics
from backend.studio import state as states
from backend.studio.spec import Spec, Tile

RUNS: OrderedDict[str, dict] = OrderedDict()
KEPT = 50
_lock = threading.Lock()


def _ask(sql: str, source: dict) -> dict:
    return strategy.run("run_sql_query", {"query": sql}, source)[0]


def run_tile(spec: Spec, tile: Tile, state: states.DashboardState, source: dict) -> dict:
    conditions = states.conditions(spec, state, tile.id)
    sql = semantics.tile_sql(spec, tile, conditions)
    shown = {"tile_id": tile.id, "kind": tile.kind, "title": tile.title, "sql": sql}
    try:
        output = _ask(sql, source)
        checks = []
        if tile.kind == "kpi":
            value = output["rows"][0][0]
            shown["value"] = value
            if conditions:  # the same measure with nothing filtered: filtering cannot add to it
                everything = _ask(semantics.total_sql(spec, tile.measure, []), source)
                whole, lowest = everything["rows"][0]
                checks.append(invariants.filtered_within_unfiltered(value, whole, lowest))
        else:
            shown["rows"] = output["rows"]
            shown["highlight"] = states.highlighted(state, tile.id)
            total = _ask(semantics.total_sql(spec, tile.measure, conditions), source)
            checks.append(
                invariants.breakdown_matches_total(
                    output["rows"], total["rows"][0][0], output["row_count"] > len(output["rows"])
                )
            )
        checks = [c for c in checks if c is not None]
        shown.update(
            status="done",
            checks=[vars(c) for c in checks],
            level=invariants.level(checks),
        )
    except (UnsafeQuery, ExecutionError, LookupError) as error:
        shown.update(status="failed", error=str(error), checks=[], level="Spec checked")
    return shown


def _work(run_id: str, spec: Spec, state: states.DashboardState, source: dict) -> None:
    run = RUNS[run_id]
    try:
        for tile in spec.tiles:
            run["tiles"][tile.id] = run_tile(spec, tile, state, source)
        run["status"] = "done"
    except Exception as error:  # a bug here must end the run, not leave the page waiting
        run.update(status="failed", error=str(error))


def start(spec: Spec, state: states.DashboardState, source: dict, version: str, engine: str) -> str:
    run_id = uuid4().hex
    with _lock:
        RUNS[run_id] = {
            "status": "running",
            "tiles": {},
            "dataset_version": version,
            "engine": engine,
        }
        while len(RUNS) > KEPT:
            RUNS.popitem(last=False)
    threading.Thread(target=_work, args=(run_id, spec, state, source), daemon=True).start()
    return run_id
