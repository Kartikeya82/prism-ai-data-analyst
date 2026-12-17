"""Running a dashboard: the planner turns the tiles into the fewest queries, the engine answers them
a few at a time, and each tile comes back with its checks.

A run is a background thread that fills in tiles as they finish; the page polls GET /runs/{id}.
One engine serves the whole dashboard (the one chosen when the run starts). At most four queries run
at once on DuckDB and two on Spark (PRISM_STUDIO_CONCURRENCY_DUCKDB / _SPARK); a query that takes
longer than PRISM_STUDIO_QUERY_SECONDS (30; 120 on Spark, PRISM_STUDIO_SPARK_QUERY_SECONDS) fails its tiles. Cancelling a run stops queries that
have not started; one already inside the engine finishes (the engine cannot be interrupted) and its
result is kept for the next run.
"""

import copy
import os
import threading
from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, field
from uuid import uuid4

from backend.data import registry
from backend.data.duckdb_runner import UnsafeQuery
from backend.engines import strategy
from backend.execution.sandbox import ExecutionError
from backend.studio import charts, invariants, links, pages, planner, semantics
from backend.studio import state as states
from backend.studio.spec import ADDITIVE, CHART_KINDS, DERIVED, NEVER_RISES, Spec, Tile

RUNS: OrderedDict[str, dict] = OrderedDict()
KEPT = 50
_lock = threading.Lock()
_CANCELLED: dict[str, threading.Event] = {}

_CACHE: OrderedDict[tuple, Future] = OrderedDict()  # (dataset, version, engine, sql) -> its result
CACHE_KEPT = 256
_io = ThreadPoolExecutor(max_workers=16, thread_name_prefix="studio-query")


def _limit(name: str, default: int) -> int:
    return max(1, int(os.environ.get(name, default)))


SLOTS = {
    "duckdb": threading.BoundedSemaphore(_limit("PRISM_STUDIO_CONCURRENCY_DUCKDB", 4)),
    "spark": threading.BoundedSemaphore(_limit("PRISM_STUDIO_CONCURRENCY_SPARK", 2)),
}


def _seconds(engine: str = "duckdb") -> float:
    """A query's time limit. Spark gets longer: the first query of a session starts the JVM."""
    if engine.startswith("spark"):
        return float(os.environ.get("PRISM_STUDIO_SPARK_QUERY_SECONDS", "120"))
    return float(os.environ.get("PRISM_STUDIO_QUERY_SECONDS", "30"))


class Cancelled(Exception):
    pass


@dataclass
class Context:
    """What one run needs to ask the engine."""

    source: dict
    version: str
    engine: str
    run: dict
    cancel: threading.Event
    prefer: str = "auto"  # "auto", "spark" or "duckdb": what strategy.run is told for every query
    queries: int = 0
    counting: threading.Lock = field(default_factory=threading.Lock)


def _slots(engine: str) -> threading.BoundedSemaphore:
    return SLOTS["spark" if engine.startswith("spark") else "duckdb"]


def _execute(sql: str, ctx: Context) -> dict:
    """One query, inside a concurrency slot and a time limit."""
    slots = _slots(ctx.engine)
    slots.acquire()
    if ctx.cancel.is_set():  # waited for a slot while the run was cancelled
        slots.release()
        raise Cancelled()
    started = _io.submit(strategy.run, "run_sql_query", {"query": sql}, ctx.source, ctx.prefer)
    started.add_done_callback(lambda _: slots.release())  # freed when the engine is done, not early
    try:
        return started.result(timeout=_seconds(ctx.engine))[0]
    except FutureTimeout:
        raise ExecutionError(
            f"This query took longer than {_seconds(ctx.engine):g} seconds and was given up on."
        ) from None


def _ask(sql: str, ctx: Context) -> dict:
    """The rows for a query. The same query on the same data version is run once, however many
    tiles or runs ask for it."""
    linked = tuple(sorted((ctx.source.get("lookup_versions") or {}).items()))
    key = (ctx.source["dataset_id"], ctx.version, ctx.engine, sql, linked)
    with _lock:
        waiting = _CACHE.get(key)
        mine = waiting is None
        if mine:
            if ctx.cancel.is_set():
                raise Cancelled()
            waiting = _CACHE[key] = Future()
            while len(_CACHE) > CACHE_KEPT:
                _CACHE.popitem(last=False)
        else:
            _CACHE.move_to_end(key)
    if mine:
        try:
            waiting.set_result(_execute(sql, ctx))
            with ctx.counting:
                ctx.queries += 1
                ctx.run["queries"] = ctx.queries
        except BaseException as error:
            with _lock:
                _CACHE.pop(key, None)
            waiting.set_exception(error)
            raise
    try:
        return copy.deepcopy(waiting.result())
    except Cancelled:  # the run that was asking was cancelled, not this one: ask again
        if ctx.cancel.is_set():
            raise
        return _ask(sql, ctx)


def _fail(shown: dict, error: str) -> dict:
    shown.update(status="failed", error=error, checks=[], level="Spec checked")
    return shown


_OPS = {
    "sum": "Sum of",
    "average": "Average of",
    "count": "Count of",
    "distinct_count": "Number of different values of",
    "min": "Lowest value of",
    "max": "Highest value of",
}


_CALCULATIONS = {
    "growth": lambda m, base: f"Change in ({base}) against the previous period",
    "yoy": lambda m, base: f"Change in ({base}) against the same period a year earlier",
    "mom": lambda m, base: f"Change in ({base}) against the previous month",
    "previous_period": lambda m, base: f"The previous period's value of ({base})",
    "ytd": lambda m, base: f"({base}) added up from the start of each year",
    "percent_of_total": lambda m, base: (
        f"Share of the total of ({base}) over "
        + (
            "every row that passes the filters"
            if m.total == "all_rows"
            else "every row that passes the filters except those on the tile's own dimension"
        )
    ),
    "running_total": lambda m, base: f"Running total of ({base}), in the order shown",
    "rank": lambda m, base: f"Rank of ({base}), highest first; tied groups share a rank "
    + (
        "skipping the next ranks, as 1, 1, 3"
        if m.ties == "skip"
        else "without skipping any, as 1, 1, 2"
    ),
}


def _measure_text(spec: Spec, measure_id: str) -> str:
    parts = {m.id: m for m in spec.measures}
    m = parts[measure_id]
    if m.op == "ratio":
        return f"{_measure_text(spec, m.numerator)} divided by {_measure_text(spec, m.denominator)}"
    if m.op in _CALCULATIONS:
        return _CALCULATIONS[m.op](m, _measure_text(spec, m.of))
    return f"{_OPS[m.op]} {m.field}" if m.field else "Number of rows"


def _method(spec: Spec, tile: Tile, state: states.DashboardState) -> str:
    """How the tile's numbers are worked out, in words, from the spec alone (no model)."""
    text = "; ".join(_measure_text(spec, i) for i in tile.measure_ids)
    if tile.dimension:
        dimension = next(d for d in spec.dimensions if d.id == tile.dimension)
        grain = semantics.grain_of(dimension, state)
        text += (
            f", for each {grain} of {dimension.field}" if grain else f", for each {dimension.field}"
        )
    filters = states.describe(spec, state, tile.id)
    return text + (f". Filtered to {'; '.join(filters)}." if filters else ".")


def finish_tile(
    spec: Spec,
    tile: Tile,
    conditions: list,
    state: states.DashboardState,
    output: dict,
    ctx: Context,
) -> dict:
    """A tile's numbers, notes and checks from the rows its query returned."""
    shown = {"tile_id": tile.id, "kind": tile.kind, "title": tile.title}
    shown.update(engine=ctx.engine, dataset_version=ctx.version)
    try:
        shown["sql"] = semantics.tile_sql(spec, tile, conditions, state)
        shown["method"] = _method(spec, tile, state)
        extra = semantics.extra_sql(spec, tile, conditions, state)
        if extra:  # a comparison's months with data, a share's total
            output = {**output, "extra": {k: _ask(sql, ctx)["rows"] for k, sql in extra.items()}}
        if tile.kind in CHART_KINDS:
            shown.update(
                charts.shape(spec, tile, output, state, lambda q: _ask(q, ctx), conditions)
            )
            shown["method"] = charts.method(spec, tile, state, shown, shown["method"])
        else:
            shown.update(semantics.shape(spec, tile, output, state, conditions))
        charts.apply_styles(tile, shown)  # conditional formatting of a table or a matrix
        if shown.pop("is_empty", False):
            shown["empty"] = {
                "message": "No data for this selection",
                "active": states.describe(spec, state, tile.id),
            }
        if tile.kind != "kpi":
            shown["highlight"] = states.highlighted(state, tile.id)
        checks = _checks(spec, tile, conditions, state, shown, ctx)
        if semantics.used_tables(
            spec
        ):  # a linked table must not repeat rows (its data may have changed)
            counts = [_ask(semantics.rows_sql(spec, j), ctx)["rows"][0][0] for j in (True, False)]
            checks.append(invariants.join_keeps_rows(*counts))
        shown.update(
            status="done", checks=[vars(c) for c in checks], level=invariants.level(checks)
        )
    except semantics.NotAvailable as why:
        shown.update(
            status="done", value=None, display="n/a", note=str(why), checks=[], level="Spec checked"
        )
    except Cancelled:
        shown.update(status="cancelled", checks=[], level="Spec checked")
    except (UnsafeQuery, ExecutionError, LookupError) as error:
        _fail(shown, str(error))
    except Exception as error:  # a fault in one tile must not take the others down with it
        _fail(shown, f"This tile could not be worked out ({type(error).__name__}: {error}).")
    shown.pop("cut_off", None)
    shown.pop("engine_cut", None)
    return shown


def _checks(
    spec: Spec,
    tile: Tile,
    conditions: list,
    state: states.DashboardState,
    shown: dict,
    ctx: Context,
) -> list:
    """The checks that apply to this tile. Each may cost one more query, so only applicable ones run."""
    parts = {m.id: m for m in spec.measures}
    record = links.with_joins(
        spec, registry.get(ctx.source["dataset_id"])
    )  # + linked tables, if any
    if charts.own_query(tile):  # its own checks: the parts add up, and a recount in pandas
        return charts.checks.run(
            spec, tile, conditions, state, shown, lambda q: _ask(q, ctx), record, ctx.version
        )
    measure = parts[tile.measure_ids[0]]
    found = charts.checks.extra(tile, shown)
    if tile.kind == "kpi":
        if measure.op not in DERIVED and shown["value"] is not None:
            if measure.op in ("count", "distinct_count"):
                matched = _ask(semantics.total_sql(spec, measure.id, conditions), ctx)["rows"][0][2]
                found.append(invariants.count_within_rows([shown["value"]], matched))
            if conditions and measure.op in NEVER_RISES:
                everything = _ask(semantics.total_sql(spec, measure.id, []), ctx)["rows"][0]
                found.append(
                    invariants.filtered_within_unfiltered(
                        shown["value"], everything[0], everything[1]
                    )
                )
    else:
        pairs = [[row[0], row[1]] for row in shown["rows"]]  # a table's first measure column
        if measure.op in ADDITIVE and not any(value is None for _, value in pairs):
            row = _ask(semantics.total_sql(spec, measure.id, conditions), ctx)["rows"][0]
            found.append(invariants.breakdown_matches_total(pairs, row[0], shown["cut_off"]))
            if measure.op == "count":
                found.append(invariants.count_within_rows([v for _, v in pairs], row[2]))
        elif measure.op in ("count", "distinct_count") and pairs:
            row = _ask(semantics.total_sql(spec, measure.id, conditions), ctx)["rows"][0]
            found.append(
                invariants.count_within_rows([v for _, v in pairs if v is not None], row[2])
            )
        elif measure.op in ("percent_of_total", "running_total", "rank") and pairs:
            found += _calculation_checks(spec, tile, measure, conditions, shown, pairs, ctx)
    if record is not None:
        try:
            found.append(
                invariants.recount(record, ctx.version, spec, tile, conditions, state, shown)
            )
        except (OSError, ValueError):  # the file cannot be read again: no recount, so not Verified
            pass
    return [c for c in found if c is not None]


def _calculation_checks(spec, tile, measure, conditions, shown, pairs, ctx) -> list:
    """Checks on a share, a running total or a rank that need no second reading of the file."""
    values = [v for _, v in pairs]
    if measure.op == "rank":
        return [invariants.ranks_are_consistent(values, measure.ties)]
    total = _ask(semantics.total_sql(spec, measure.of, conditions), ctx)["rows"][0]
    if measure.op == "percent_of_total":
        found = [invariants.shares_within_bounds(values) if total[1] >= 0 else None]
        if measure.total == "all_rows":
            found.append(invariants.shares_add_up(values, shown["cut_off"]))
        return found
    by_date = any(d.id == tile.dimension and d.grain for d in spec.dimensions)
    if by_date and any(label == "Unknown" for label, _ in pairs):
        return []  # rows with no date are not in the running total, so the total does not apply
    if (
        by_date
    ):  # a running total by date ends at the latest date, whatever order the rows are shown in
        values = [v for _, v in sorted(pairs, key=lambda pair: pair[0])]
    return [invariants.running_ends_at_total(values, total[0], shown["cut_off"])]


def _do(job: planner.Job, spec: Spec, state, ctx: Context, prepared: dict) -> None:
    """Run one query of the plan and finish its tiles; a merge that was cut short is run tile by tile."""
    run = ctx.run
    try:
        if ctx.cancel.is_set():
            raise Cancelled()
        split = planner.split(job, _ask(job.sql, ctx), spec)
        if split is None:
            for alone in job.alone:
                _do(alone, spec, state, ctx, prepared)
            return
    except Cancelled:
        for tile in job.tiles:
            shown = {"tile_id": tile.id, "kind": tile.kind, "title": tile.title}
            run["tiles"][tile.id] = {
                **shown,
                "status": "cancelled",
                "checks": [],
                "level": "Spec checked",
            }
        return
    except (UnsafeQuery, ExecutionError, LookupError) as error:
        if job.alone:  # one tile may be the cause: ask them one by one, so that only it fails
            for alone in job.alone:
                _do(alone, spec, state, ctx, prepared)
            return
        for tile in job.tiles:
            shown = {"tile_id": tile.id, "kind": tile.kind, "title": tile.title}
            run["tiles"][tile.id] = _fail(shown, str(error))
        return
    for tile in job.tiles:
        run["tiles"][tile.id] = finish_tile(
            spec, tile, prepared[tile.id], state, split[tile.id], ctx
        )


def _work(run_id: str, spec: Spec, state: states.DashboardState, ctx: Context) -> None:
    run = ctx.run
    try:
        prepared, ready = {}, []
        for tile in pages.run_tiles(spec, state):
            conditions = states.conditions(spec, state, tile.id)
            try:
                ready.append((tile, conditions, semantics.tile_sql(spec, tile, conditions, state)))
                prepared[tile.id] = conditions
            except semantics.NotAvailable:  # the tile explains itself without a query
                run["tiles"][tile.id] = finish_tile(spec, tile, conditions, state, {}, ctx)
        jobs = planner.plan(spec, state, ready)
        run["planned"] = len(jobs)
        width = _limit(
            (
                "PRISM_STUDIO_CONCURRENCY_SPARK"
                if ctx.engine.startswith("spark")
                else "PRISM_STUDIO_CONCURRENCY_DUCKDB"
            ),
            2 if ctx.engine.startswith("spark") else 4,
        )
        with ThreadPoolExecutor(max_workers=width) as pool:
            for future in [pool.submit(_do, j, spec, state, ctx, prepared) for j in jobs]:
                future.result()
        run["status"] = "cancelled" if ctx.cancel.is_set() else "done"
    except Exception as error:  # a bug here must end the run, not leave the page waiting
        run.update(status="failed", error=str(error))
    finally:
        with _lock:
            _CANCELLED.pop(run_id, None)


def unsupported_on_spark(
    spec: Spec, state: states.DashboardState, nullable: set[str] | None
) -> list[str]:
    """What stops this dashboard from running on Spark, one sentence per tile; [] when it can.

    Queries are never translated, so a tile whose query uses anything Spark may read differently
    refuses the whole dashboard rather than leaving it half on each engine. This parses every
    query a run could send (the tile's own and its check queries); nothing is executed.
    """
    from backend.engines import sql_subset

    linked = frozenset(t.alias for t in semantics.used_tables(spec)) or None
    reasons = []
    for tile in pages.run_tiles(spec, state):
        conditions = states.conditions(spec, state, tile.id)
        try:
            queries = [semantics.tile_sql(spec, tile, conditions, state)]
            if linked:
                queries.append(semantics.rows_sql(spec, True))  # the check that no row is repeated
        except semantics.NotAvailable:
            continue  # explains itself without a query
        queries += charts.extra_queries(spec, tile, conditions, state)
        for measure_id in tile.measure_ids:
            queries.append(semantics.total_sql(spec, measure_id, conditions))
            queries.append(semantics.total_sql(spec, measure_id, []))
        queries += semantics.extra_sql(spec, tile, conditions, state).values()
        for sql in queries:
            try:
                sql_subset.check(sql, nullable, linked)
            except sql_subset.Unsupported as why:
                reasons.append(f"'{tile.title}' cannot run on Spark: {why}.")
                break
    return reasons


def _new_run(version: str, engine: str) -> dict:
    return {
        "status": "running",
        "tiles": {},
        "dataset_version": version,
        "engine": engine,
        "planned": 0,
        "queries": 0,
    }


def start(
    spec: Spec,
    state: states.DashboardState,
    source: dict,
    version: str,
    engine: str,
    prefer: str = "auto",
    note: str | None = None,
) -> str:
    run_id = uuid4().hex
    cancel = threading.Event()
    run = _new_run(version, engine)
    if note:
        run["note"] = note
    with _lock:
        RUNS[run_id] = run
        _CANCELLED[run_id] = cancel
        while len(RUNS) > KEPT:
            RUNS.popitem(last=False)
    ctx = Context(source, version, engine, run, cancel, prefer)
    threading.Thread(target=_work, args=(run_id, spec, state, ctx), daemon=True).start()
    return run_id


def execute(
    spec: Spec,
    state: states.DashboardState,
    source: dict,
    version: str,
    engine: str,
    prefer: str = "auto",
) -> dict:
    """Run to the end in this thread and return the finished run (for an export; not kept in RUNS)."""
    run = _new_run(version, engine)
    _work("", spec, state, Context(source, version, engine, run, threading.Event(), prefer))
    return run


def cancel(run_id: str) -> bool:
    """Stop an outdated run. True if it was still running."""
    with _lock:
        event = _CANCELLED.get(run_id)
    if event is None:
        return False
    event.set()
    return True
