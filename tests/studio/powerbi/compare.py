"""Opens each exported dashboard in Power BI Desktop, loads its data, runs the DAX that each tile and
state amounts to, and compares with what Studio shows. Windows only; needs Power BI Desktop and no
other copy of it running.

    python -m tests.studio.powerbi.compare            # all five, writes tests/studio/powerbi_results.md
    python -m tests.studio.powerbi.compare --only 2

The numbers come from the exported model's own measures (the same DAX the report's visuals use), run
under the filters and selections of each state. Sorting, top-N and cross-filtering as drawn by the
report are seen in the screenshot saved for each dashboard (tests/studio/powerbi/shots/).
"""

import argparse
import io
import json
import math
import os
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

import pandas as pd
import psutil

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from backend.data import registry  # noqa: E402
from backend.db import sqlite  # noqa: E402
from backend.studio import links, pages, runner, semantics  # noqa: E402
from backend.studio import state as states  # noqa: E402
from backend.studio.charts import histogram  # noqa: E402
from backend.studio.powerbi import dax_map, package, pbir, pbir_charts  # noqa: E402
from backend.studio.spec import lookup_field, parse  # noqa: E402
from backend.studio.state import UNKNOWN  # noqa: E402
from benchmarks import studio_data, studio_linked  # noqa: E402
from tests.studio.helpers import BASE  # noqa: E402
from tests.studio.powerbi import dashboards  # noqa: E402

HERE = Path(__file__).parent
BIN: Path | None = None  # Desktop's bin folder, found from the running process
RESULTS = ROOT / "tests" / "studio" / "powerbi_results.md"
LEVELS = {"year": "Year", "quarter": "Quarter", "month": "Month"}


# --- DAX the tiles amount to ----------------------------------------------------------------


def _q(text: str) -> str:
    return '"' + text.replace('"', '""') + '"'


def _filter(c, spec=None) -> str:
    if spec is not None and lookup_field(
        spec, c.field
    ):  # Weeks 14-15: the calculated column says Unknown
        column = dax_map.column("data", c.field)
        return f"FILTER(ALL({column}), {column} IN {{{', '.join(_q(v) for v in c.values)}}})"
    if c.start or c.end:
        date = "'Date'[Date]"
        parts = []
        for op, day in ((">=", c.start), ("<=", c.end)):
            if day:
                y, m, d = day.split("-")
                parts.append(f"{date} {op} DATE({int(y)}, {int(m)}, {int(d)})")
        return f"FILTER(ALL({date}), {' && '.join(parts)})"
    target = f"'Date'[{LEVELS[c.grain]}]" if c.grain else dax_map.column("data", c.field)
    values = [v for v in c.values if v != UNKNOWN]
    choices = []
    if values:
        choices.append(f"{target} IN {{{', '.join(_q(v) for v in values)}}}")
    if UNKNOWN in c.values:
        choices.append(f"ISBLANK({target})")
    return f"FILTER(ALL({target}), {' || '.join(choices)})"


def _group(spec, dimension) -> str:
    grain = dimension.grain
    return f"'Date'[{LEVELS[grain]}]" if grain else dax_map.column("data", dimension.field)


TWO_WAY = ("stacked_bar", "stacked_bar_100", "stacked_area", "matrix", "small_multiples")


def _calculate(measure: str, filters: list[str], more: str = "") -> str:
    return f"CALCULATE({', '.join([f'[{measure}]', *filters, *([more] if more else [])])})"


def dax_extra(spec, tile, conditions) -> dict[str, str]:
    """Queries beyond the tile's own (Weeks 10-12): a waterfall's start and end totals."""
    if tile.kind != "waterfall":
        return {}
    names = dax_map.measure_names(spec)
    filters = [_filter(c, spec) for c in conditions]
    out = {}
    for key, period in zip(("start", "end"), tile.periods):
        day = dax_map.column("data", dax_map.day_column(spec))
        a, b = (
            f"DATE({int(p[:4])}, {int(p[5:7])}, {int(p[8:10])})" for p in (period.start, period.end)
        )
        keep = f"FILTER(ALL({day}), {day} >= {a} && {day} <= {b})"
        out[key] = f'EVALUATE ROW("v", {_calculate(names[tile.measure], filters, keep)})'
    return out


def dax_for(spec, tile, conditions) -> str:
    names = dax_map.measure_names(spec)
    filters = [_filter(c, spec) for c in conditions]
    measures = [names[i] for i in tile.measure_ids]
    if tile.kind == "kpi":
        inner = ", ".join([f"[{measures[0]}]", *filters])
        return f'EVALUATE ROW("v", CALCULATE({inner}))'
    if tile.kind == "gauge":
        target = pbir_charts.target_measure(tile) if tile.target is not None else measures[1]
        return (
            f'EVALUATE ROW("v", {_calculate(measures[0], filters)}, '
            f'"t", {_calculate(target, filters)})'
        )
    if (
        tile.kind == "histogram"
    ):  # a count by the bin's label, rows with no value dropped by the measure
        label = dax_map.column("data", pbir_charts.bin_label_column(tile.field))
        count = pbir_charts.count_measure(tile)
        args = ", ".join([label, *filters, '"v0", [' + count + "]"])
        return f"EVALUATE SUMMARIZECOLUMNS({args})"
    dimension = next(d for d in spec.dimensions if d.id == tile.dimension)
    if tile.kind in TWO_WAY:
        series = next(d for d in spec.dimensions if d.id == tile.series)
        body = (
            f"SUMMARIZECOLUMNS({_group(spec, dimension)}, {_group(spec, series)}, "
            + "".join(f"{f}, " for f in filters)
            + f'"v0", [{measures[0]}])'
        )
        return "EVALUATE " + body
    if tile.kind == "waterfall":
        measures = [pbir_charts.change_measure(tile)]
    if tile.kind == "funnel":
        stages = ", ".join(_q(s) for s in tile.stages)
        column = dax_map.column("data", dimension.field)
        filters = [*filters, f"FILTER(ALL({column}), {column} IN {{{stages}}})"]
    columns = ", ".join(f'"v{n}", [{m}]' for n, m in enumerate(measures))
    body = f"SUMMARIZECOLUMNS({', '.join([_group(spec, dimension), *filters, columns])})"
    if dimension.top:
        order = "ASC" if dimension.sort == "value_asc" else "DESC"
        body = f"TOPN({dimension.top}, {body}, [v0], {order})"
    return "EVALUATE " + body


# --- Studio side ----------------------------------------------------------------------------


def close(a, b) -> bool:
    if a is None or b is None:
        return a is b
    return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-9)


def _label(value) -> str:
    return UNKNOWN if value is None else str(value)


def _sorted_like_studio(rows: list, spec, tile) -> list:
    dimension = next(d for d in spec.dimensions if d.id == tile.dimension)
    order = semantics.sort_name(dimension, dimension.grain, True)
    if order == "label_asc":
        return sorted(rows, key=lambda r: r[0])
    if order == "label_desc":
        return sorted(rows, key=lambda r: r[0], reverse=True)
    sign = -1 if order == "value_desc" else 1
    return sorted(rows, key=lambda r: (r[1] is None, sign * (r[1] or 0), r[0]))


_NONE = object()  # a key one side does not have


def _compare_values(ours: dict, theirs: dict) -> tuple[str, str]:
    """Studio's values against Power BI's, key by key. A key Power BI leaves out (it drops rows whose
    measures are all blank) where Studio shows 0 or n/a is a known difference, not a mismatch."""
    notes = []
    for key in sorted(set(ours) | set(theirs), key=str):
        a, b = ours.get(key, _NONE), theirs.get(key, _NONE)
        if b is _NONE and a in (0, 0.0, None):
            notes.append(f"{key}: {a} in Studio, no row in Power BI")
        elif a is _NONE and b in (0, 0.0, None):
            notes.append(f"{key}: not in Studio, {b} in Power BI")
        elif a is _NONE or b is _NONE:
            return "MISMATCH", f"{key!r} only in {'Studio' if b is _NONE else 'Power BI'}"
        elif a is not None and b is None:
            notes.append(f"{key}: {a} in Studio, blank in Power BI")
        elif not close(a, b):
            return "MISMATCH", f"{key!r}: Studio {a!r}, Power BI {b!r}"
    if notes:
        return "known difference", "; ".join(dict.fromkeys(notes))[:200]
    return "match", f"{len(ours)} values"


def compare_chart(spec, tile, shown: dict, got: dict, extra: dict) -> tuple[str, str]:
    """The Week 11-12 charts whose numbers are not one value per group of one dimension."""
    rows = got.get("rows") or []
    if tile.kind in TWO_WAY:
        theirs = {(_label(r[0]), _label(r[1])): r[2] for r in rows}
        if tile.kind == "matrix":
            ours = {
                (r, c): v
                for r, line in zip(shown.get("row_labels", []), shown.get("cells", []))
                for c, v in zip(shown.get("column_labels", []), line)
            }
        else:
            ours = {
                (c, s["label"]): v
                for s in shown.get("series", [])
                for c, v in zip(shown.get("categories", []), s["values"])
            }
        return _compare_values(ours, theirs)
    if tile.kind == "scatter":
        theirs = {(_label(r[0]), axis): r[1 + n] for r in rows for n, axis in enumerate("xy")}
        ours = {
            (p[0], axis): p[1 + n] for p in shown.get("points", []) for n, axis in enumerate("xy")
        }
        return _compare_values(ours, theirs)
    if tile.kind == "gauge":
        row = rows[0] if rows else [None, None]
        return _compare_values(
            {"value": shown.get("value"), "target": shown.get("target")},
            {"value": row[0], "target": row[1]},
        )
    if tile.kind == "waterfall":
        theirs = {("step", _label(r[0])): r[1] for r in rows}
        for key in ("start", "end"):
            got_one = extra.get(key, {}).get("rows") or [[None]]
            theirs[(key,)] = (
                got_one[0][0] or 0
            )  # a total over no rows: 0 in Studio, blank in Power BI
        ours = {
            ((s["kind"], s["label"]) if s["kind"] == "step" else (s["kind"],)): s["value"]
            for s in shown.get("steps", [])
        }
        return _compare_values(ours, theirs)
    if tile.kind == "funnel":
        theirs = {_label(r[0]): r[1] for r in rows}
        return _compare_values({s["label"]: s["value"] for s in shown.get("stages", [])}, theirs)
    if tile.kind == "treemap":
        parts = shown.get("tree", [])
        named = {p["label"]: p["value"] for p in parts if "groups" not in p}
        other = next((p for p in parts if "groups" in p), None)
        theirs_all = {_label(r[0]): r[1] for r in rows}
        theirs = {k: v for k, v in theirs_all.items() if k in named}
        ours = dict(named)
        if other is not None:
            rest = [v for k, v in theirs_all.items() if k not in named]
            ours["(Other)"], theirs["(Other)"] = other["value"], sum(v or 0 for v in rest)
            if len(rest) != other["groups"]:
                return (
                    "MISMATCH",
                    f"Other holds {other['groups']} groups in Studio, {len(rest)} in Power BI",
                )
        elif len(theirs_all) != len(named):
            return "MISMATCH", f"{len(named)} groups in Studio, {len(theirs_all)} in Power BI"
        status, detail = _compare_values(ours, theirs)
        if status != "MISMATCH" and other is not None:
            return (
                "known difference",
                f"Power BI draws no 'Other'; its {other['groups']} groups add up to Studio's",
            )
        return status, detail
    raise ValueError(f"no comparison for {tile.kind}")


def compare_histogram(shown: dict, got: dict) -> tuple[str, str]:
    """Power BI's count in each bin against Studio's count in the same bin (`shown["fixed"]`: Studio's own bin
    query on the export's edges, under the state's filters). Without a filter Studio's own bins must be the
    export's. A bin with no rows is not drawn by Power BI; under a filter Studio cuts new bins."""
    theirs = {r[0]: r[1] for r in got.get("rows") or [] if r[0] is not None}
    status, detail = _compare_values(shown["fixed"], theirs)
    studio = {b["label"]: b["count"] for b in shown.get("bins", [])}
    if status == "MISMATCH":
        return status, detail
    if not shown["filtered"] and studio != shown["fixed"]:
        return "MISMATCH", "Studio's bins are not the export's bins"
    if shown["filtered"] and set(studio) != set(shown["fixed"]):
        note = "Studio re-bins the filtered rows; Power BI keeps the whole data's bins"
        return "known difference", note + ("; " + detail if status != "match" else "")
    return status, detail


def compare_tile(spec, tile, shown: dict, got: dict, display_of, extra=None) -> tuple[str, str]:
    """('match' | 'known difference' | 'MISMATCH', detail) for one tile."""
    if "error" in got:
        return "MISMATCH", f"Power BI could not run the query: {got['error'][:160]}"
    if shown["status"] != "done":
        return "MISMATCH", f"Studio did not finish the tile: {shown.get('error')}"
    if tile.kind == "histogram":
        return compare_histogram(shown, got)
    if tile.kind in (*TWO_WAY, "scatter", "gauge", "waterfall", "funnel", "treemap"):
        for name, one in (extra or {}).items():
            if "error" in one:
                return "MISMATCH", f"Power BI could not run the {name} query: {one['error'][:160]}"
        if shown.get("display") == "n/a":  # Studio explains itself (a pie of too many slices...)
            return "known difference", f"n/a in Studio: {shown.get('note', '')[:150]}"
        return compare_chart(spec, tile, shown, got, extra or {})
    if tile.kind == "kpi":
        theirs = got["rows"][0][0] if got["rows"] else None
        ours = shown.get("value")
        if close(ours, theirs):
            return "match", f"{ours!r}"
        if ours in (0, 0.0) and theirs is None:
            return "known difference", "a total over no rows: 0 in Studio, blank in Power BI"
        return "MISMATCH", f"Studio {ours!r}, Power BI {theirs!r}"
    ours = {r[0]: r[1:] for r in shown["rows"]}
    theirs = {_label(r[0]): r[1:] for r in got["rows"]}
    notes = []
    dimension = next(d for d in spec.dimensions if d.id == tile.dimension)
    if dimension.top:  # ties at the cut may be chosen differently; compare the values then
        cut = sorted((v[0] for v in ours.values() if v[0] is not None))
        if sorted(v[0] for v in theirs.values() if v[0] is not None) == cut:
            if set(ours) != set(theirs):
                notes.append("ties at the cut: same values, other group names")
            ours = theirs = {i: v for i, v in enumerate(sorted(ours.values(), key=lambda v: v[0]))}
    for label in sorted(set(ours) | set(theirs), key=str):
        a, b = ours.get(label), theirs.get(label)
        if b is None and a is not None and all(x is None for x in a):
            notes.append(f"{label}: no value in Studio, group omitted in Power BI")
            continue
        if a is None or b is None:
            return "MISMATCH", f"group {label!r} only in {'Studio' if b is None else 'Power BI'}"
        for x, y in zip(a, b):
            if x in (0, 0.0) and y is None:
                notes.append(f"{label}: 0 in Studio, blank in Power BI")
            elif not close(x, y):
                return "MISMATCH", f"group {label!r}: Studio {x!r}, Power BI {y!r}"
    rows = [[label, *values] for label, values in theirs.items()]
    if (
        not dimension.top
        and rows
        and [r[0] for r in _sorted_like_studio(rows, spec, tile)]
        != [r[0] for r in shown["rows"] if r[0] in theirs]
    ):
        return "MISMATCH", "the groups rank in a different order"
    return (
        ("known difference", "; ".join(dict.fromkeys(notes))[:200])
        if notes
        else (
            "match",
            f"{len(ours)} groups",
        )
    )


# --- Desktop -------------------------------------------------------------------------------


def _powershell(*args) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", *args],
        capture_output=True,
        text=True,
        timeout=600,
    )


def _engine(port: int, action: str, in_file="", out_file="") -> subprocess.CompletedProcess:
    extra = ["-In", str(in_file), "-Out", str(out_file)] if in_file else []
    return _powershell(
        "-File",
        str(HERE / "engine.ps1"),
        "-Port",
        str(port),
        "-Action",
        action,
        "-Bin",
        str(BIN),
        *extra,
    )


def open_in_desktop(pbip: Path) -> tuple[psutil.Process, int]:
    """Start Desktop on the project; return it and its engine's port once the model has loaded."""
    if any(p.name().lower() == "pbidesktop.exe" for p in psutil.process_iter()):
        raise SystemExit("Power BI Desktop is already running; close it first (it is not touched).")
    os.startfile(pbip)  # noqa: S606
    desktop = engine = None
    try:
        return _wait_for_model(desktop, engine)
    except BaseException:
        for p in psutil.process_iter(["name"]):  # a copy this run started and could not use
            if p.info["name"].lower() == "pbidesktop.exe":
                close_desktop(p)
        raise


def _wait_for_model(desktop, engine) -> tuple[psutil.Process, int]:
    last = ""
    deadline = time.time() + 150
    while time.time() < deadline:
        time.sleep(4)
        found = [
            p for p in psutil.process_iter(["name"]) if p.info["name"].lower() == "pbidesktop.exe"
        ]
        if found and desktop is None:
            desktop = found[0]
            global BIN
            BIN = Path(desktop.exe()).parent
        if desktop and engine is None:
            kids = [
                c for c in desktop.children(recursive=True) if c.name().lower() == "msmdsrv.exe"
            ]
            engine = kids[0] if kids else None
        if engine:
            ports = [
                c.laddr.port for c in engine.net_connections(kind="inet") if c.status == "LISTEN"
            ]
            if ports:
                tried = _engine(ports[0], "refresh")
                if tried.returncode == 0:
                    return desktop, ports[0]
                last = (tried.stdout + tried.stderr)[-400:]
    print("last refresh attempt:", last, flush=True)
    raise RuntimeError(
        "Power BI Desktop did not load the project in four minutes (see its window)."
    )


def screenshot(desktop: psutil.Process, path: Path) -> None:
    script = HERE / "shot.ps1"
    _powershell("-File", str(script), "-ProcessId", str(desktop.pid), "-Path", str(path))


def close_desktop(desktop: psutil.Process) -> None:
    for p in [*desktop.children(recursive=True), desktop]:
        try:
            p.kill()
        except psutil.Error:
            pass
    time.sleep(3)


def _relationships(found: dict, columns: dict) -> list[str]:
    """The model's relationships as Desktop holds them, one line each: from and to column, the cardinality of
    each end (1 one, 2 many) and the cross-filter direction (1 one way, 2 both ways)."""
    if "error" in found or "error" in columns:
        return [f"could not be read: {found.get('error') or columns.get('error')}"]
    names = {r[0]: r[1] for r in columns["rows"]}
    ends = {1: "one", 2: "many"}
    ways = {1: "single direction", 2: "both directions"}
    return [
        f"{names.get(a, a)} ({ends.get(fc, fc)}) to {names.get(b, b)} ({ends.get(tc, tc)}), "
        f"{ways.get(way, way)}, {'active' if active else 'inactive'}"
        for a, b, fc, tc, way, active in found["rows"]
    ]


# --- one dashboard --------------------------------------------------------------------------


def check(number: int, build, client, files: dict, work: Path) -> dict:
    kind = build.__name__
    upload = files[dashboards.KINDS[number - 1]]
    lookups = {}  # Weeks 14-15: the linked tables, uploaded and their links accepted
    if isinstance(upload, dict):
        upload, others = upload["sales"], {k: v for k, v in upload.items() if k != "sales"}
    else:
        others = {}
    uploaded = client.post(
        "/datasets/upload", files={"file": (upload.name, upload.read_bytes())}
    ).json()
    for key, path in others.items():
        there = client.post("/datasets/upload", files={"file": (path.name, path.read_bytes())})
        accepted = client.post(
            f"{BASE}/relationships",
            json={
                "main": {"dataset_id": uploaded["dataset_id"], "column": key},
                "lookup": {"dataset_id": there.json()["dataset_id"], "column": key},
            },
        )
        assert accepted.status_code == 201, accepted.text
    record = registry.get(uploaded["dataset_id"])
    frame = pd.read_parquet(upload)
    made = client.post(f"{BASE}/dashboards", json={"dataset_id": uploaded["dataset_id"]}).json()
    title, _, body, plan = dashboards.spec_for(build, made["spec"]["dataset"], frame, made["spec"])
    saved = client.put(f"{BASE}/dashboards/{made['id']}", json=body)
    assert saved.status_code == 200, saved.text
    spec = parse(body)
    lookups = {t.alias: registry.get(t.dataset_id) for t in semantics.used_tables(spec)}
    integral = package.rows(spec, record, lookups)[1]
    exported = client.post(f"{BASE}/dashboards/{made['id']}/export/powerbi", json={})
    assert exported.status_code == 200, exported.text
    folder = work / f"d{number}"
    zipfile.ZipFile(io.BytesIO(exported.content)).extractall(folder)
    model = next(folder.glob("*.SemanticModel")) / "definition" / "expressions.tmdl"
    model.write_bytes(
        model.read_text(encoding="utf-8")
        .replace('DataFolder = ""', f'DataFolder = "{folder / "data"}\\"')
        .encode("utf-8")
    )
    pbip = next(folder.glob("*.pbip"))
    desktop, port = open_in_desktop(pbip)
    out = {"title": title, "kind": kind, "rows": []}
    try:
        queries, wanted = {}, []
        source = links.source(spec, uploaded["dataset_id"])  # with the linked tables it uses
        version = registry.version_id(record)
        bins = package.histogram_bins(
            spec, package._frame(record["path"], Path(record["path"]).stat().st_mtime_ns)
        )
        if lookups:  # the relationships as the model holds them, for the results file
            queries["model|relationships"] = (
                "SELECT [FromColumnID], [ToColumnID], [FromCardinality], [ToCardinality], "
                "[CrossFilteringBehavior], [IsActive] FROM $SYSTEM.TMSCHEMA_RELATIONSHIPS"
            )
            queries["model|columns"] = (
                "SELECT [ID], [ExplicitName], [TableID] FROM $SYSTEM.TMSCHEMA_COLUMNS"
            )
        for name, raw in plan.items():
            state = states.parse(spec, raw)
            run = runner.execute(spec, state, source, version, "duckdb")
            for tile in pages.run_tiles(spec, state):  # the page on show (Week 13)
                key = f"{name}|{tile.id}"
                queries[key] = dax_for(spec, tile, states.conditions(spec, state, tile.id))
                for name_, sql in dax_extra(
                    spec, tile, states.conditions(spec, state, tile.id)
                ).items():
                    queries[f"{key}|{name_}"] = sql
                if tile.kind == "kpi":
                    parts = {m.id: m for m in spec.measures}
                    measure = parts[tile.measure_ids[0]]
                    queries[key + "|fmt"] = (
                        f'EVALUATE ROW("v", FORMAT(CALCULATE([{dax_map.measure_names(spec)[measure.id]}], '
                        f'{", ".join(_filter(c, spec) for c in states.conditions(spec, state, tile.id)) or "TRUE()"}), '
                        f"{_q(dax_map.format_string(measure, integral, parts.get(measure.of)))}))"
                    ).replace(", TRUE())", ")")
                shown = run["tiles"][tile.id]
                if tile.kind == "histogram":  # Studio's own count in each of the export's bins
                    edges = bins[tile.field]
                    conditions = states.conditions(spec, state, tile.id)
                    sql = histogram.bins_sql(
                        spec, tile, list(conditions), [e[0] for e in edges] + [edges[-1][1]]
                    )
                    context = runner.Context(source, version, "duckdb", {}, threading.Event())
                    counted = runner._ask(sql, context)["rows"][0]
                    shown = {**shown, "filtered": bool(conditions), "fixed": {e[2]: c for e, c in zip(edges, counted)}}  # fmt: skip
                wanted.append((name, tile, shown))
        qfile, rfile = work / f"q{number}.json", work / f"r{number}.json"
        qfile.write_text(json.dumps(queries), encoding="utf-8")
        done = _engine(port, "query", qfile, rfile)
        if done.returncode != 0 or not rfile.exists():
            raise RuntimeError(
                f"the engine query failed: {done.stdout[-300:]} {done.stderr[-300:]}"
            )
        got = json.loads(rfile.read_text(encoding="utf-8"))
        if lookups:
            out["model"] = _relationships(got["model|relationships"], got["model|columns"])
        for name, tile, shown in wanted:
            extra = {
                k.rsplit("|", 1)[1]: v
                for k, v in got.items()
                if k.startswith(f"{name}|{tile.id}|") and not k.endswith("|fmt")
            }
            status, detail = compare_tile(spec, tile, shown, got[f"{name}|{tile.id}"], None, extra)
            if (
                tile.kind == "kpi"
                and status != "MISMATCH"
                and shown.get("display") not in (None, "n/a")
            ):
                theirs = got.get(f"{name}|{tile.id}|fmt", {}).get("rows", [[None]])
                theirs = theirs[0][0] if theirs else None
                if theirs in (None, "") and shown.get("value") in (0, 0.0):
                    status, detail = (
                        "known difference",
                        "no rows: Studio shows 0, Power BI shows blank",
                    )
                elif theirs != shown["display"]:
                    status, detail = (
                        "MISMATCH",
                        f"shown as {shown['display']!r} in Studio, {theirs!r} in Power BI",
                    )
            out["rows"].append(
                {
                    "state": name,
                    "tile": tile.id,
                    "kind": tile.kind,
                    "status": status,
                    "detail": detail,
                }
            )
        shots = HERE / "shots"
        shots.mkdir(exist_ok=True)
        screenshot(desktop, shots / f"dashboard{number}.png")
    finally:
        close_desktop(desktop)
    for page in spec.pages[1:]:  # Week 13: each other page, opened as the active page, for the eye
        listing = next(folder.glob("*.Report")) / "definition" / "pages" / "pages.json"
        meta = json.loads(listing.read_text(encoding="utf-8"))
        meta["activePageName"] = pbir._page_name(spec, page)
        listing.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        desktop, _ = open_in_desktop(pbip)
        try:
            time.sleep(15)  # the page draws after the model has loaded
            screenshot(desktop, HERE / "shots" / f"dashboard{number}_{page.id}.png")
        finally:
            close_desktop(desktop)
    return out


def write(results: list[dict]) -> None:
    lines = [
        "# Power BI results (Weeks 9-15)",
        "",
        f"Power BI Desktop {BIN.parent.name.split('_')[1] if BIN else '?'}; checked {time.strftime('%d %b %Y')} by "
        "`python -m tests.studio.powerbi.compare`. Each tile's numbers are the exported model's own measures, "
        "run in Power BI Desktop under the same filters and selections as Studio (see the script for how a state "
        "becomes a query), compared with Studio's tile: values to 1e-9, group by group, the ranking of groups, "
        "and each total's display text against DAX `FORMAT` with the exported format string.",
        "",
    ]
    for n, r in enumerate(results, 1):
        if n == 6:
            lines += [
                "# Weeks 10-12: calculations, intermediate and advanced charts",
                "",
                "Added by the review of Weeks 10-12 (`docs/studio-review-week10-12.md`). Charts are compared value "
                "by value: each (group, series) cell of a stack, matrix or small multiples, each point of a "
                "scatter, each step and the start and end of a waterfall, each funnel stage, each treemap "
                "rectangle (Studio's 'Other' against the sum of the groups it holds), a gauge's value and target. "
                "How the report draws them (roles, conditional formatting, small multiples) is seen in the "
                "screenshots.",
                "",
                "Role names, from Desktop 2.161.851.0's own visual capabilities and the drawn report: waterfall "
                "Category, Y; treemap Group, Values; gauge Y, TargetValue; column and line charts Category, "
                "Series, Y, Y2 and Rows (the small-multiples well); matrix Rows, Columns, Values; funnel Category, "
                "Y (seen to draw; not found in the installed files). Conditional formatting: `values.backColor` "
                "and `values.dataBars` with `selector.metadata` draw, but a colour only once its selector also "
                "names every cell (`dataViewWildcard`).",
                "",
            ]
        if n == 10:
            lines += [
                "# Week 13: pages, drill-through and tooltip pages",
                "",
                "Added by the review of Week 13 (`docs/studio-review-week13.md`). A state on a detail page is "
                "Studio's drill: the value, plus everything that restricted the clicked tile (the dashboard's "
                "filters, the clicked tile's page filters and the selections on its page); a tooltip state is what "
                "`POST /tooltip` runs. Power BI's numbers are the exported measures under the same filters. Each "
                "other page was also opened as the active page and photographed "
                "(`powerbi/shots/dashboard{n}_{page}.png`).",
                "",
            ]
        if n == 15:
            lines += [
                "# Comparisons by date group and a histogram (18 Dec 2026)",
                "",
                "Added with `docs/studio-powerbi-comparisons.md`. Year on year, month on month, previous period and year to "
                "date shown by date group are exported (one measure that also serves a card), and a histogram is a column "
                "chart of a count by two calculated columns. A histogram's expected counts are Studio's own bin query "
                "(`histogram.bins_sql`) run on the export's bins under the state's filters; without a filter Studio's own "
                "bins must be the export's. Under a filter Studio cuts new bins, so only the counts per export bin are compared.",
                "",
            ]
        if n == 17:
            lines += [
                "# Review of the comparisons by date group (23 Dec 2026)",
                "",
                "Added by `docs/studio-review-powerbi-comparisons.md`. Dashboard 17 runs on the clean data moved 366 days "
                "earlier (`leap_file`: 1 Jan 2024 onwards, so the first year is a leap year with rows on 29 February): cards "
                "whose earlier period starts before the Date table's first day, every comparison at every grain, year to "
                "date across a year boundary. Dashboard 18 puts comparisons on the linked data, with a lookup filter, a "
                "click on a lookup bar and a detail page.",
                "",
            ]
        if n == 12:
            lines += [
                "# Weeks 14-15: linked tables",
                "",
                "Added by the review of Weeks 14-15 (`docs/studio-review-week14-15.md`). The linked benchmark "
                "(`benchmarks/studio_linked`): sales with customers_unique and products, accepted through "
                "`POST /relationships`, exported with both lookup files. A lookup field in Power BI is the calculated "
                "column on 'data' (`COALESCE(RELATED(...), \"Unknown\")`) that the visuals and slicers bind to, so a "
                "filter on it is the slicer's filter. Dashboard 14 adds keys Power BI could read differently. The "
                "relationships are read from the loaded model (`$SYSTEM.TMSCHEMA_RELATIONSHIPS`).",
                "",
            ]
        counts = {
            s: sum(1 for x in r["rows"] if x["status"] == s)
            for s in ("match", "known difference", "MISMATCH")
        }
        lines += [
            f"## {n}. {r['title']}",
            "",
            f"{counts['match']} match, {counts['known difference']} known differences, {counts['MISMATCH']} mismatches. Screenshot: `powerbi/shots/dashboard{n}.png`.",
            "",
        ]
        if r.get("model"):
            lines += ["Relationships in the loaded model:", ""]
            lines += [f"- {line}" for line in r["model"]] + [""]
        odd = [x for x in r["rows"] if x["status"] != "match"]
        if odd:
            lines += ["| State | Tile | Result | Detail |", "|---|---|---|---|"]
            lines += [
                f"| {x['state']} | {x['tile']} | {x['status']} | {x['detail']} |" for x in odd
            ]
            lines.append("")
    lines.append((Path(__file__).parent / "checklist.md").read_text(encoding="utf-8"))
    RESULTS.write_text("\n".join(lines), encoding="utf-8")


def linked_files(folder: Path) -> dict:
    """The linked benchmark (sales, customers_unique, products), and the same with odd keys: a lookup row with no
    key (left out of the export: Power BI loads no blank key on the one side) and an empty-text key named by
    some sales rows; the products file is called order.parquet (its table is `order`, an SQL keyword). A key
    with a space at the end blocks the export (tests/studio/test_studio_week14_15_review.py). Each:
    {"sales": path, key column: lookup path}."""
    made = studio_linked.make(folder / "plain")
    odd = folder / "odd"
    odd.mkdir(parents=True)
    sales = pd.read_parquet(made["sales"])
    named = sales.index[sales["customer_id"].notna()]
    sales.loc[named[:30], "customer_id"] = ""
    customers = pd.read_parquet(made["customers_unique"])
    extra = pd.DataFrame(
        {
            "customer_id": [None, ""],
            "customer_name": ["No key", "Empty key"],
            "segment": ["NoKey", "EmptyKey"],
            "country": ["Nowhere", "Nowhere"],
        }
    )
    sales.to_parquet(odd / "sales.parquet", index=False)
    pd.concat([customers, extra], ignore_index=True).to_parquet(
        odd / "customers_unique.parquet", index=False
    )
    pd.read_parquet(made["products"]).to_parquet(odd / "order.parquet", index=False)
    return {
        dashboards.LINKED: {
            "sales": made["sales"],
            "customer_id": made["customers_unique"],
            "product_id": made["products"],
        },
        dashboards.LINKED_ODD: {
            "sales": odd / "sales.parquet",
            "customer_id": odd / "customers_unique.parquet",
            "product_id": odd / "order.parquet",
        },
    }


def leap_file(clean: Path) -> Path:
    """The clean data 366 days earlier: 1 Jan 2024 onwards, so the first year is a leap year with rows on 29 Feb.
    North's rows of May 2024 have no amount: a month with rows and no value (Studio's year to date is n/a there).
    """
    frame = pd.read_parquet(clean)
    for column in ("order_date", "shipment_date", "delivery_date"):
        frame[column] = frame[column] - pd.Timedelta(days=366)
    may = (frame["region"] == "North") & (frame["order_date"].dt.strftime("%Y-%m") == "2024-05")
    frame.loc[may, "amount"] = None
    path = clean.parent / "studio_leap.parquet"
    frame.to_parquet(path, index=False)
    return path


def main() -> None:
    arguments = argparse.ArgumentParser()
    arguments.add_argument("--only", type=int)
    only = arguments.parse_args().only
    work = Path(tempfile.mkdtemp(prefix="prism-pbi-"))
    sqlite.STORE = work
    from backend.main import app

    clean, hard = studio_data.make(work / "data")
    client = TestClient(app, base_url="http://localhost")
    files = {"clean": clean, "hard": hard, **linked_files(work / "linked")}
    files[dashboards.LEAP] = leap_file(clean)
    results = []
    for number, build in enumerate(dashboards.BUILDERS, 1):
        if only and number != only:
            continue
        print(f"dashboard {number}: {build.__name__}", flush=True)
        results.append(check(number, build, client, files, work))
        print(
            {
                s: sum(1 for x in results[-1]["rows"] if x["status"] == s)
                for s in ("match", "known difference", "MISMATCH")
            },
            flush=True,
        )
    if not only:
        write(results)
    else:
        for line in results[0].get("model", []):
            print("model:", line)
        for x in results[0]["rows"]:
            if x["status"] != "match":
                print(x["state"], "|", x["tile"], "|", x["status"], "|", x["detail"])


if __name__ == "__main__":
    main()
