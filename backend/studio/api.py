"""The Studio API, mounted at /api/studio. Every response names the dataset version and the engine."""

from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import JSONResponse, Response, StreamingResponse

from backend.data import registry
from backend.engines import metadata, strategy
from backend.execution.sandbox import ExecutionError
from backend.studio import ask as asking
from backend.studio import (
    compat,
    events,
    export_html,
    hierarchies,
    links,
    migrations,
    pages,
    patches,
    profile,
    relationships,
    remap,
    runner,
    semantics,
    starter,
)
from backend.studio import state as states
from backend.studio import store
from backend.studio.powerbi import package as powerbi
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


def _engine(dataset_id: str, prefer: str = "auto") -> str:
    try:
        return strategy.pick("run_sql_query", {"dataset_id": dataset_id}, prefer).label
    except ExecutionError as error:
        raise HTTPException(409, str(error)) from None


def _prefer(body: dict | None) -> str:
    """The engine the page asks for: "auto" (Prism's rule), "spark" or "duckdb"."""
    asked = (body or {}).get("engine", "auto")
    if asked not in ("auto", "spark", "duckdb"):
        raise HTTPException(422, "The engine must be auto, spark or duckdb.")
    return asked


def _nullable(record: dict, spec=None) -> set[str] | None:
    try:
        found = set(metadata.read(record["path"])["nullable"])
    except (OSError, ValueError, KeyError):
        return None  # unknown: every column may hold nulls
    for table in (
        spec.tables if spec is not None else []
    ):  # a join leaves gaps in a linked table's columns
        found |= {f"{table.alias}.{c.name}" for c in table.columns}
    return found


def _dashboard(dashboard_id: str) -> dict:
    found = store.load(dashboard_id)
    if found is None:
        raise HTTPException(404, "That dashboard does not exist.")
    try:
        current = migrations.migrate(found["spec"])
    except migrations.MigrationError as error:
        raise HTTPException(409, str(error)) from None
    if current != found["spec"]:
        store.rewrite(dashboard_id, current)  # in place: an undo to an old step must not add a step
        found = store.load(dashboard_id)
    return found


def _view(found: dict, window: str | None = None) -> dict:
    record = _dataset(found["dataset_id"])
    current = store.holder(found["id"])
    return {
        "id": found["id"],
        "spec": found["spec"],
        "compatibility": _fit(parse(found["spec"]), record),
        "dataset_version": registry.version_id(record),
        "engine": _engine(found["dataset_id"]),
        "can_undo": found["can_undo"],
        "can_redo": found["can_redo"],
        "lock": {"held_by_another_window": current is not None and current != window},
    }


def _fit(spec, record: dict) -> dict:
    """Whether the dashboard fits the data now: the main dataset and every table it links."""
    return compat.check(spec, record["schema"]["columns"], links.lookup_state(spec))


def _locked(dashboard_id: str, window: str | None) -> JSONResponse | None:
    if store.may_edit(dashboard_id, window):
        return None
    return _refuse(
        409, ["Another window is editing this dashboard. Take over editing to change it."]
    )


@router.post("/dashboards", status_code=201)
def create(body: dict):
    """body: {"dataset_id"}. Starts from the smallest useful dashboard for the dataset."""
    record = _dataset(body.get("dataset_id", ""))
    dataset = {
        "dataset_id": record["id"],
        "version": registry.version_id(record),
        "columns": [{"name": c["name"], "type": c["type"]} for c in record["schema"]["columns"]],
    }
    spec = starter.build(dataset, profile.build(record["id"]))
    spec, _ = links.sync(spec, record["id"])  # the links already accepted for this dataset
    return _view(_dashboard(store.create(record["id"], spec)))


@router.get("/dashboards/{dashboard_id}")
def load(dashboard_id: str, x_studio_window: str | None = Header(None)):
    return _view(_dashboard(dashboard_id), x_studio_window)


def _replace(dashboard_id: str, body: dict, summary: str, window: str | None):
    found = _dashboard(dashboard_id)
    if (refused := _locked(dashboard_id, window)) is not None:
        return refused
    try:
        spec = parse(body)
    except SpecError as error:
        return _refuse(422, error.reasons)
    if spec.dataset.dataset_id != found["dataset_id"]:
        return _refuse(422, ["A dashboard cannot be moved to a different dataset."])
    if reasons := _unsound_hierarchies(spec, found):
        return _refuse(422, reasons)
    new, _ = links.sync(spec.model_dump(mode="json"), found["dataset_id"])
    if new["tables"] != [t.model_dump(mode="json") for t in spec.tables]:
        spec = parse(new)  # accepted links are copied in, so a dashboard carries its own
    store.save(dashboard_id, spec.model_dump(mode="json"), summary)
    return _view(_dashboard(dashboard_id), window)


def _unsound_hierarchies(spec, found: dict) -> list[str]:
    """The reasons a new or changed hierarchy does not hold in the data (one already saved is not asked again)."""
    saved = {
        (h.get("id"), tuple(h.get("levels", []))) for h in found["spec"].get("hierarchies", [])
    }
    reasons = []
    for h in spec.hierarchies:
        if (h.id, tuple(h.levels)) in saved:
            continue
        try:
            reasons += hierarchies.check(h.levels, {"dataset_id": found["dataset_id"]})["reasons"]
        except ExecutionError as error:
            reasons.append(f"Hierarchy '{h.id}' could not be checked: {error}")
    return reasons


@router.post("/dashboards/{dashboard_id}/links")
def copy_links(dashboard_id: str, x_studio_window: str | None = Header(None)):
    """Copy the links accepted for this dataset into the dashboard, so that their columns can be picked. Links
    it already has are kept; one whose data has changed since it was checked is skipped, with the reason.
    """
    found = _dashboard(dashboard_id)
    new, skipped = links.sync(found["spec"], found["dataset_id"])
    if new["tables"] == found["spec"].get("tables", []):
        return {**_view(found, x_studio_window), "skipped": skipped}
    done = _replace(dashboard_id, new, "Linked tables added", x_studio_window)
    if isinstance(done, dict):
        done["skipped"] = skipped
    return done


@router.put("/dashboards/{dashboard_id}")
def save(dashboard_id: str, body: dict, x_studio_window: str | None = Header(None)):
    return _replace(dashboard_id, body, "Saved", x_studio_window)


@router.post("/dashboards/{dashboard_id}/patch")
def patch(dashboard_id: str, body: dict, x_studio_window: str | None = Header(None)):
    """body: {"patch": {"ops": [...]}, "summary"?}: a confirmed change, applied to the saved spec,
    checked, and recorded in the history. (A body with "spec" instead saves that whole spec.)"""
    found = _dashboard(dashboard_id)
    if "patch" not in body:
        return _replace(
            dashboard_id, body.get("spec", {}), body.get("summary") or "Changed", x_studio_window
        )
    try:
        change = patches.parse_patch(body["patch"])
        new = patches.apply(found["spec"], change)
    except patches.PatchError as error:
        return _refuse(422, error.reasons)
    return _replace(
        dashboard_id, new, body.get("summary") or patches.summary(change), x_studio_window
    )


@router.post("/hierarchies/check")
def check_hierarchy(body: dict):
    """body: {"dataset_id", "levels": [broadest, ..., finest]}: whether every value of each level belongs to
    exactly one value of the level above, and if not, the child values that break it. Without "levels",
    the hierarchies the data supports."""
    record = _dataset(body.get("dataset_id", ""))
    source = {"dataset_id": record["id"]}
    levels = body.get("levels")
    try:
        if levels is None:
            return {"proposals": hierarchies.propose(record["schema"]["columns"], source)}
        kinds = {c["name"]: c["type"] for c in record["schema"]["columns"]}
        if (
            not isinstance(levels, list)
            or not all(isinstance(n, str) for n in levels)
            or len(levels) < 2
            or len(set(levels)) != len(levels)
        ):
            return _refuse(422, ["Name at least two different columns, broadest first."])
        missing = [n for n in levels if n not in kinds]
        if missing:
            return _refuse(422, [f"The data has no column '{name}'." for name in missing])
        wrong = [n for n in levels if kinds[n] not in ("categorical", "boolean")]
        if wrong:
            return _refuse(422, [f"'{name}' is not a category column." for name in wrong])
        return hierarchies.check(levels, source)
    except ExecutionError as error:
        return _refuse(409, [str(error)])


# --- links between datasets (Week 14) ---------------------------------------------------------------


def _ends(body: dict) -> tuple[dict, dict]:
    main, lookup = body.get("main"), body.get("lookup")
    if not (isinstance(main, dict) and isinstance(lookup, dict)):
        raise HTTPException(422, "Name the main column and the lookup column of the link.")
    return main, lookup


def _checked(body: dict) -> dict:
    main, lookup = _ends(body)
    try:
        return relationships.check(main, lookup, _prefer(body), body.get("measure"))
    except relationships.RelationshipError as error:
        raise HTTPException(error.status, error.message) from None
    except ExecutionError as error:
        raise HTTPException(409, str(error)) from None


def _versions(main: dict, lookup: dict) -> tuple[str, str]:
    return (
        registry.version_id(_dataset(main["dataset_id"])),
        registry.version_id(_dataset(lookup["dataset_id"])),
    )


@router.post("/relationships/check")
def check_relationship(body: dict):
    """body: {"main": {dataset_id, column}, "lookup": {...}, "measure"?, "engine"?}: whether the link can be
    made, why not, its duplicate keys and orphan counts. Nothing is saved."""
    return _checked(body)


@router.post("/relationships/suggest")
def suggest_relationships(body: dict):
    """body: {"main_dataset_id", "lookup_dataset_ids"?, "engine"?}: links from the main dataset to the others
    (all the others when no list is given), each with its check and what was decided about it before.
    """
    main_id = body.get("main_dataset_id", "")
    main = _dataset(main_id)
    asked = body.get("lookup_dataset_ids")
    if asked is None:
        # The same file uploaded twice is one table: offer the newest copy of each file name, never a copy of the
        # main file itself, and keep any dataset a decision was already made about.
        decided_before = {link["lookup"]["dataset_id"] for link in store.links(main_id)}
        seen: set[str] = set()
        lookups = []
        for r in registry.recent():
            if r["id"] in decided_before:
                lookups.append(r["id"])
            elif r["name"] != main["name"] and r["name"] not in seen:
                lookups.append(r["id"])
            seen.add(r["name"])
    else:
        lookups = asked
    if not isinstance(lookups, list):
        raise HTTPException(422, "lookup_dataset_ids must be a list.")
    try:
        found = relationships.suggest(main_id, [d for d in lookups if d != main_id], _prefer(body))
    except relationships.RelationshipError as error:
        raise HTTPException(error.status, error.message) from None
    except ExecutionError as error:
        raise HTTPException(409, str(error)) from None
    decided = {
        (
            link["main"]["dataset_id"],
            link["main"]["column"],
            link["lookup"]["dataset_id"],
            link["lookup"]["column"],
        ): link
        for link in store.links(main_id)
    }
    for item in found:
        before = decided.get(
            (
                item["main"]["dataset_id"],
                item["main"]["column"],
                item["lookup"]["dataset_id"],
                item["lookup"]["column"],
            )
        )
        item["id"] = before["id"] if before else None
        item["decision"] = before["status"] if before else "proposed"
    return {"suggestions": found}


@router.post("/relationships", status_code=201)
def accept_relationship(body: dict):
    """body: {"main", "lookup"}: accept the link. It is checked again here; a link that would double-count is
    refused (422) with its duplicate keys, and nothing is saved."""
    main, lookup = _ends(body)
    got = _checked(body)
    if not got["ok"]:
        return JSONResponse(
            {"detail": " ".join(got["reasons"]), "reasons": got["reasons"], "check": got},
            status_code=422,
        )
    link = store.save_link(
        {"dataset_id": main["dataset_id"], "column": main["column"]},
        {"dataset_id": lookup["dataset_id"], "column": lookup["column"]},
        "accepted",
        _versions(main, lookup),
        got["cardinality"],
        got["orphans"],
    )
    return relationships.describe(link)


@router.post("/relationships/reject")
def reject_relationship(body: dict):
    """body: {"main", "lookup"}: remember that this proposed link is not wanted (it can be accepted later)."""
    main, lookup = _ends(body)
    for side in (main, lookup):
        _dataset(side.get("dataset_id", ""))
    link = store.save_link(
        {"dataset_id": main["dataset_id"], "column": main["column"]},
        {"dataset_id": lookup["dataset_id"], "column": lookup["column"]},
        "rejected",
        _versions(main, lookup),
    )
    return relationships.describe(link)


@router.get("/relationships")
def list_relationships(dataset_id: str | None = None):
    """The decided links, or those with `dataset_id` at either end. `stale` marks a link whose datasets have a
    new version since it was checked."""
    return {"relationships": [relationships.describe(link) for link in store.links(dataset_id)]}


@router.delete("/relationships/{link_id}")
def remove_relationship(link_id: str):
    """Forget a decision: the link is a proposal again."""
    if not store.delete_link(link_id):
        raise HTTPException(404, "That link is not saved.")
    return {"deleted": True}


@router.post("/dashboards/{dashboard_id}/tooltip")
def tooltip(dashboard_id: str, body: dict):
    """body: {"tile", "value", "state"?, "engine"?}: the tooltip page's tiles for one value of `tile`,
    computed now. Identical queries are answered from the run cache, so a second hover is free."""
    found = _dashboard(dashboard_id)
    record = _dataset(found["dataset_id"])
    spec = parse(found["spec"])
    tile = next((t for t in spec.tiles if t.id == body.get("tile")), None)
    if tile is None or tile.tooltip is None:
        return _refuse(422, ["That tile has no tooltip."])
    value = body.get("value")
    if not isinstance(value, str):
        return _refuse(422, ["Say which value the pointer is on."])
    try:
        given = states.parse(spec, body.get("state", {}))
        state = given.model_copy(
            update={
                "page": tile.tooltip,
                "drill": states.Drill(
                    tile=tile.id, values=[value], from_page=pages.page_id(spec, tile)
                ),
            }
        )
        states.parse(spec, state.model_dump(mode="json"))
    except states.StateError as error:
        return _refuse(422, error.reasons)
    prefer = _prefer(body)
    version, engine = registry.version_id(record), _engine(found["dataset_id"], prefer)
    if engine.startswith("spark"):
        reasons = runner.unsupported_on_spark(spec, state, _nullable(record, spec))
        if reasons:
            return _refuse(409, reasons)
    page = pages.get(spec, tile.tooltip)
    done = runner.execute(
        spec, state, links.source(spec, found["dataset_id"]), version, engine, prefer
    )
    return {
        "page": {"id": page.id, "title": page.title},
        "tiles": done["tiles"],
        "queries": done["queries"],
        "engine": engine,
        "dataset_version": version,
    }


@router.post("/dashboards/{dashboard_id}/ask")
def ask(dashboard_id: str, body: dict):
    """body: {"request"}. A proposed change, a question with choices, or a sentence saying why not.
    Nothing is changed; a proposed change is confirmed with POST /patch."""
    found = _dashboard(dashboard_id)
    request = str(body.get("request", "")).strip()
    if not request:
        return _refuse(422, ["Say what to change."])
    if len(request) > 500:
        return _refuse(422, ["Keep the request under 500 characters."])
    page = body.get("page")  # a tile asked for on a page lands on that page
    answer = asking.respond(request, found["spec"], found["dataset_id"], page)
    if page and page != found["spec"]["pages"][0]["id"] and isinstance(answer.get("patch"), list):
        for op in answer["patch"]:
            if (
                op.get("op") == "add"
                and op.get("kind") == "tile"
                and isinstance(op.get("value"), dict)
            ):
                op["value"].setdefault("page", page)
    return answer


def _step(dashboard_id: str, direction: int, window: str | None):
    _dashboard(dashboard_id)
    if (refused := _locked(dashboard_id, window)) is not None:
        return refused
    if not store.step(dashboard_id, direction):
        return _refuse(409, ["There is nothing to " + ("undo." if direction < 0 else "redo.")])
    return _view(_dashboard(dashboard_id), window)


@router.post("/dashboards/{dashboard_id}/undo")
def undo(dashboard_id: str, x_studio_window: str | None = Header(None)):
    return _step(dashboard_id, -1, x_studio_window)


@router.post("/dashboards/{dashboard_id}/redo")
def redo(dashboard_id: str, x_studio_window: str | None = Header(None)):
    return _step(dashboard_id, 1, x_studio_window)


@router.post("/dashboards/{dashboard_id}/lock")
def lock(dashboard_id: str, body: dict):
    """body: {"window", "take_over"?}. Called when a window opens and every few seconds after. The
    first window holds editing; a second one is read-only until it takes over."""
    _dashboard(dashboard_id)
    window = body.get("window")
    if not window:
        return _refuse(422, ["A window name is needed to hold the edit lock."])
    return {"held": store.acquire(dashboard_id, window, bool(body.get("take_over")))}


@router.post("/dashboards/{dashboard_id}/remap")
def remap_fields(dashboard_id: str, body: dict, x_studio_window: str | None = Header(None)):
    """body: {"mapping": {old column: new column}}. An empty mapping accepts the data as it is now
    (a dashboard marked Changed). A mapping that still leaves a missing column is refused."""
    found = _dashboard(dashboard_id)
    if (refused := _locked(dashboard_id, x_studio_window)) is not None:
        return refused
    record = _dataset(found["dataset_id"])
    mapping = body.get("mapping") or {}
    current = {c["name"] for c in record["schema"]["columns"]}
    tables = {}
    for table in found["spec"].get(
        "tables", []
    ):  # a linked table is renewed from its dataset as it is now
        there = registry.get(table["dataset_id"])
        if there is not None:
            tables[table["alias"]] = (there["schema"]["columns"], registry.version_id(there))
            current |= {f"{table['alias']}.{c['name']}" for c in there["schema"]["columns"]}
    gone = sorted(new for new in mapping.values() if new not in current)
    if gone:
        return _refuse(422, [f"The data has no column '{name}'." for name in gone])
    new = remap.apply(
        found["spec"], mapping, record["schema"]["columns"], registry.version_id(record), tables
    )
    return _replace(dashboard_id, new, "Updated to the current data", x_studio_window)


@router.post("/dashboards/{dashboard_id}/run")
def run(dashboard_id: str, body: dict | None = None):
    found = _dashboard(dashboard_id)
    record = _dataset(found["dataset_id"])
    spec = parse(found["spec"])
    fit = _fit(spec, record)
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
    prefer = _prefer(body)
    version, engine = registry.version_id(record), _engine(found["dataset_id"], prefer)
    if engine.startswith("spark"):
        reasons = runner.unsupported_on_spark(spec, state, _nullable(record, spec))
        if reasons:
            return _refuse(409, [*reasons, "Switch this dashboard to DuckDB to run it."])
    note = None
    if (body or {}).get("switched_from"):
        note = (
            f"Results now come from {engine}, not {str(body['switched_from'])[:40]}: the dashboard "
            "was switched to a different engine."
        )
    run_id = runner.start(
        spec, state, links.source(spec, found["dataset_id"]), version, engine, prefer, note
    )
    return {"run_id": run_id, "dataset_version": version, "engine": engine, "note": note}


@router.get("/runs/{run_id}")
def results(run_id: str):
    found = runner.RUNS.get(run_id)
    if found is None:
        raise HTTPException(404, "That run does not exist.")
    return found


@router.delete("/runs/{run_id}")
def cancel(run_id: str):
    """Stop an outdated run: queries that have not started are not started."""
    if run_id not in runner.RUNS:
        raise HTTPException(404, "That run does not exist.")
    return {"cancelled": runner.cancel(run_id)}


@router.get("/datasets/events")
def dataset_events():
    """Server-sent events: new_version, renamed and deleted, for the datasets Prism holds."""
    return StreamingResponse(
        events.stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
    )


@router.get("/dashboards/{dashboard_id}/filters/{filter_id}/options")
def filter_options(dashboard_id: str, filter_id: str):
    """What the filter bar offers for a filter: category values (at most 500), or the date range."""
    found = _dashboard(dashboard_id)
    spec = parse(found["spec"])
    filter_ = next((f for f in pages.all_filters(spec) if f.id == filter_id), None)
    if filter_ is None:
        raise HTTPException(404, "That dashboard has no such filter.")
    try:
        output = strategy.run(
            "run_sql_query",
            {"query": semantics.options_sql(spec, filter_)},
            links.source(spec, found["dataset_id"]),
        )[0]
    except ExecutionError as error:
        raise HTTPException(409, str(error)) from None
    if filter_.kind == "date":
        first, last = output["rows"][0]
        return {"min": first, "max": last}
    values = [row[0] for row in output["rows"]]
    cut = len(values) > semantics.OPTIONS_LIMIT
    return {"values": values[: semantics.OPTIONS_LIMIT], "truncated": cut}


def _ask_engine(sql: str, source: dict) -> dict:
    return strategy.run("run_sql_query", {"query": sql}, source)[0]


@router.post("/dashboards/{dashboard_id}/export/html")
def export(dashboard_id: str, body: dict):
    """body: {"mode": "aggregated" | "include_data", "state"?, "dry_run"?}. With dry_run the answer is
    what the file would hold (for the export dialog); otherwise it is the file itself."""
    found = _dashboard(dashboard_id)
    record = _dataset(found["dataset_id"])
    spec = parse(found["spec"])
    mode = body.get("mode")
    if mode not in ("aggregated", "include_data"):
        return _refuse(422, ["Choose a mode: aggregated, or include data."])
    if _fit(spec, record)["state"] == "Broken":
        return _refuse(409, ["Map the dashboard's missing fields before exporting it."])
    if mode == "include_data" and semantics.used_tables(spec):
        return _refuse(
            422,
            [
                "The file with the rows cannot hold linked tables yet. Export without the rows, "
                "or take the linked fields off the dashboard."
            ],
        )
    try:
        state = states.parse(spec, body.get("state", {}))
    except states.StateError as error:
        return _refuse(422, error.reasons)
    pages_left_out = len(spec.pages) > 1
    spec, state = pages.flatten(spec, state)  # the file is one page: the one on show
    prefer = _prefer(body)
    source, version, engine = (
        links.source(spec, found["dataset_id"]),
        registry.version_id(record),
        _engine(found["dataset_id"], prefer),
    )
    if engine.startswith("spark"):
        reasons = runner.unsupported_on_spark(spec, state, _nullable(record, spec))
        if reasons:
            return _refuse(409, [*reasons, "Switch this dashboard to DuckDB to export it."])
    try:
        choices = {
            f.id: export_html._options(spec, f, source, _ask_engine)
            for f in spec.filters
            if f.kind == "category"
        }
        views, off = export_html.plan_views(spec, choices)
        rows = (
            export_html.rows_for(record, version, spec, state) if mode == "include_data" else None
        )
    except (ExecutionError, export_html.ExportRefused) as error:
        return _refuse(422, [str(error)])
    info = export_html.contents(mode, len(views), off, rows, spec)
    if pages_left_out:
        info["page_note"] = "The file holds the page on show only; the other pages are not in it."
    if body.get("dry_run"):
        return info
    if not info["allowed"]:
        return _refuse(
            422,
            [
                f"The rows come to about {info['megabytes']} MB, over the limit of {info['limit_megabytes']:g} MB. "
                "Narrow the filters, or export without the rows."
            ],
        )
    runs = export_html.collect(spec, state, source, version, engine, views, prefer)
    page = export_html.render(
        f"{record['name']}: Prism Studio dashboard",
        spec,
        runs,
        export_html.filters_listing(spec, choices, off),
        export_html.describe_state(spec, state),
        engine,
        version,
        rows,
    )
    name = "".join(c if c.isalnum() else "-" for c in record["name"]).strip("-") or "dashboard"
    return Response(
        page,
        media_type="text/html; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}-dashboard.html"'},
    )


@router.post("/dashboards/{dashboard_id}/export/powerbi")
def export_powerbi(dashboard_id: str, body: dict | None = None):
    """The dashboard as a Power BI project (a zip, with the rows inside). With {"dry_run": true} the
    answer says whether it can be exported, and if not, why."""
    found = _dashboard(dashboard_id)
    record = _dataset(found["dataset_id"])
    spec = parse(found["spec"])
    if _fit(spec, record)["state"] == "Broken":
        return _refuse(409, ["Map the dashboard's missing fields before exporting it."])
    title = record["name"].rsplit(".", 1)[0] + " dashboard"
    lookups = {t.alias: registry.get(t.dataset_id) for t in semantics.used_tables(spec)}
    try:
        source_mb = powerbi.preflight(spec, record, lookups)
        if (body or {}).get("dry_run"):
            return {
                "allowed": True,
                "source_megabytes": round(source_mb, 2),
                "limit_megabytes": powerbi.LIMIT_MB,
                "left_out": powerbi.pbir_charts.skipped(spec),  # Studio-only charts
            }
        data = powerbi.build(spec, record, title, lookups)
    except powerbi.ExportRefused as why:
        return _refuse(409, why.reasons)
    name = "".join(c if c.isalnum() else "-" for c in title).strip("-") or "dashboard"
    return Response(
        data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{name}-powerbi.zip"'},
    )
