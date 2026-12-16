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
from backend.studio.spec import ADDITIVE, NEVER_RISES, Spec, Tile

RUNS: OrderedDict[str, dict] = OrderedDict()
KEPT = 50
_lock = threading.Lock()


def _ask(sql: str, source: dict) -> dict:
    return strategy.run("run_sql_query", {"query": sql}, source)[0]


def run_tile(spec: Spec, tile: Tile, state: states.DashboardState, source: dict) -> dict:
    conditions = states.conditions(spec, state, tile.id)
    shown = {"tile_id": tile.id, "kind": tile.kind, "title": tile.title}
    try:
        sql = semantics.tile_sql(spec, tile, conditions, state)
        shown["sql"] = sql
        output = _ask(sql, source)
        shown.update(semantics.shape(spec, tile, output, state))
        if shown.pop("is_empty", False):
            shown["empty"] = {
                "message": "No data for this selection",
                "active": states.describe(spec, state, tile.id),
            }
        if tile.kind != "kpi":
            shown["highlight"] = states.highlighted(state, tile.id)
        checks = _checks(spec, tile, conditions, shown, source)
        shown.update(
            status="done", checks=[vars(c) for c in checks], level=invariants.level(checks)
        )
    except semantics.NotAvailable as why:
        shown.update(
            status="done", value=None, display="n/a", note=str(why), checks=[], level="Spec checked"
        )
    except (UnsafeQuery, ExecutionError, LookupError) as error:
        shown.update(status="failed", error=str(error), checks=[], level="Spec checked")
    except Exception as error:  # a fault in one tile must not take the others down with it
        shown.update(
            status="failed",
            error=f"This tile could not be worked out ({type(error).__name__}: {error}).",
            checks=[],
            level="Spec checked",
        )
    shown.pop("cut_off", None)
    return shown


def _checks(spec: Spec, tile: Tile, conditions: list, shown: dict, source: dict) -> list:
    """The checks that apply to this tile. Each costs one more query, so only applicable ones run."""
    measure = next(m for m in spec.measures if m.id == tile.measure_ids[0])
    if tile.kind == "kpi":
        if not conditions or measure.op not in NEVER_RISES or shown["value"] is None:
            return []
        whole, lowest, _ = _ask(semantics.total_sql(spec, measure.id, []), source)["rows"][0]
        check = invariants.filtered_within_unfiltered(shown["value"], whole, lowest)
        return [check] if check else []
    pairs = [[row[0], row[1]] for row in shown["rows"]]  # a table's first measure column
    if measure.op not in ADDITIVE or any(value is None for _, value in pairs):
        return []
    total = _ask(semantics.total_sql(spec, measure.id, conditions), source)["rows"][0][0]
    check = invariants.breakdown_matches_total(pairs, total, shown["cut_off"])
    return [check] if check else []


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
