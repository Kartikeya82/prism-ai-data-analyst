"""The report as PBIR files: one page, a card for each total, clustered bar, line and table visuals,
a slicer for each filter, positions scaled from Studio's 12-column grid, and the cross-filter rules
written out for every pair of visuals.
"""

import json
import re

from backend.studio.charts.formatting import COLORS
from backend.studio.powerbi import dax_map, pbir_charts
from backend.studio.powerbi.dax_map import DATE_TABLE, TABLE
from backend.studio.semantics import grain_of, has_value, sort_name
from backend.studio.spec import SELECTABLE_KINDS, Dimension, Spec, Tile
from backend.studio.state import DashboardState

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
VERSIONS = {
    "report": "3.3.0",
    "versionMetadata": "1.0.0",
    "pagesMetadata": "1.1.0",
    "page": "2.1.0",
    "visualContainer": "2.9.0",
}
PAGE_NAME = "ReportSection"
PAGE_WIDTH = 1280
COLUMN = PAGE_WIDTH / 12
ROW = 80
BAND = 64  # the strip of slicers above the tiles
GAP = 8
LEVELS = {"year": "Year", "quarter": "Quarter", "month": "Month"}
ROLES = {"kpi": "Values", "table": "Values", "bar": "Category", "line": "Category"}


def schema(kind: str) -> str:
    return f"{SCHEMA}/{kind}/{VERSIONS[kind]}/schema.json"


def _literal(text: str) -> dict:
    return {"expr": {"Literal": {"Value": "'" + text.replace("'", "''") + "'"}}}


def _column(table: str, prop: str) -> dict:
    return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": prop}}


def _measure(prop: str) -> dict:
    return {"Measure": {"Expression": {"SourceRef": {"Entity": TABLE}}, "Property": prop}}


def _projection(field: dict) -> dict:
    kind = "Measure" if "Measure" in field else "Column"
    entity = field[kind]["Expression"]["SourceRef"]["Entity"]
    prop = field[kind]["Property"]
    return {"field": field, "queryRef": f"{entity}.{prop}", "nativeQueryRef": prop}


def _category(dimension: Dimension, grain) -> dict:
    if grain:
        return _column(DATE_TABLE, LEVELS[grain])
    return _column(TABLE, dimension.field)


def _visual_name(tile_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", tile_id)[:50]


def _title(text: str) -> dict:
    return {
        "title": [
            {
                "properties": {
                    "show": {"expr": {"Literal": {"Value": "true"}}},
                    "text": _literal(text),
                }
            }
        ]
    }


def _top_n(tile: Tile, dimension: Dimension, field: dict, measure: dict, ascending: bool) -> dict:
    """Keep the first N groups by value: a filter whose values come from a ranked subquery."""
    source = {"Source": "d"}
    inside = {
        "Version": 2,
        "From": [{"Name": "d", "Entity": TABLE, "Type": 0}],
        "Select": [
            {
                "Column": {
                    "Expression": {"SourceRef": source},
                    "Property": field["Column"]["Property"],
                },
                "Name": "field",
            }
        ],
        "OrderBy": [
            {
                "Direction": 1 if ascending else 2,
                "Expression": {
                    "Measure": {
                        "Expression": {"SourceRef": source},
                        "Property": measure["Measure"]["Property"],
                    }
                },
            }
        ],
        "Top": dimension.top,
    }
    return {
        "name": f"top_{_visual_name(tile.id)}"[:50],
        "field": field,
        "type": "TopN",
        "filter": {
            "Version": 2,
            "From": [
                {"Name": "subquery", "Expression": {"Subquery": {"Query": inside}}, "Type": 2},
                {"Name": "d", "Entity": TABLE, "Type": 0},
            ],
            "Where": [
                {
                    "Condition": {
                        "In": {
                            "Expressions": [
                                {
                                    "Column": {
                                        "Expression": {"SourceRef": source},
                                        "Property": field["Column"]["Property"],
                                    }
                                }
                            ],
                            "Table": {"SourceRef": {"Source": "subquery"}},
                        }
                    }
                }
            ],
        },
    }


def _stages_filter(tile: Tile, field: dict) -> dict:
    """Keep only the funnel's stages: a categorical filter on the dimension's column."""
    prop = field["Column"]["Property"]
    source = {"Source": "d"}
    return {
        "name": f"stages_{_visual_name(tile.id)}"[:50],
        "field": field,
        "type": "Categorical",
        "filter": {
            "Version": 2,
            "From": [{"Name": "d", "Entity": TABLE, "Type": 0}],
            "Where": [
                {
                    "Condition": {
                        "In": {
                            "Expressions": [
                                {"Column": {"Expression": {"SourceRef": source}, "Property": prop}}
                            ],
                            "Values": [
                                [{"Literal": {"Value": "'" + s.replace("'", "''") + "'"}}]
                                for s in tile.stages
                            ],
                        }
                    }
                }
            ],
        },
    }


def _advanced_tile(spec: Spec, tile: Tile, place: dict, z: int) -> dict:
    """The Week 12 charts: waterfall (its change measure by the breakdown), funnel (filtered to its stages),
    treemap, gauge (the actual against its target) and small multiples (once the well's name is known).
    """
    parts = {m.id: m for m in spec.measures}
    dims = {d.id: d for d in spec.dimensions}
    names = dax_map.measure_names(spec)
    filters = []
    sorts = []
    if tile.kind == "gauge":
        target = (
            pbir_charts.target_measure(tile) if tile.target is not None else names[tile.measures[1]]
        )
        state = {
            "Y": {"projections": [_projection(_measure(names[tile.measure_ids[0]]))]},
            "TargetValue": {"projections": [_projection(_measure(target))]},
        }
        visual_type = "gauge"
    else:
        dimension = dims[tile.dimension]
        category = _category(dimension, grain_of(dimension, DashboardState()))
        measure = _measure(
            pbir_charts.change_measure(tile) if tile.kind == "waterfall" else names[tile.measure]
        )
        if tile.kind == "small_multiples":
            series = dims[tile.series]
            roles = {
                "Category": category,
                "Y": measure,
                pbir_charts.SMALL_MULTIPLES_ROLE: _category(
                    series, grain_of(series, DashboardState())
                ),
            }
            visual_type = "lineChart" if dimension.grain else "clusteredColumnChart"
        else:
            first, second = pbir_charts.ADVANCED_ROLES[tile.kind]
            roles = {first: category, second: measure}
            visual_type = dax_map.tile_kinds()[tile.kind]
        state = {
            role: {
                "projections": [
                    {**_projection(field), **({"active": True} if role == "Category" else {})}
                ]
            }
            for role, field in roles.items()
        }
        if tile.kind == "funnel":
            filters.append(_stages_filter(tile, category))
        order = sort_name(dimension, grain_of(dimension, DashboardState()), True)
        if tile.kind in ("funnel", "treemap"):  # biggest first, as Studio draws them
            order = "value_desc"
        sorts = {
            "value_desc": [(measure, "Descending"), (category, "Ascending")],
            "value_asc": [(measure, "Ascending"), (category, "Ascending")],
            "label_asc": [(category, "Ascending")],
            "label_desc": [(category, "Descending")],
        }[order]
    query: dict = {"queryState": state}
    if sorts:
        query["sortDefinition"] = {
            "sort": [{"field": f, "direction": d} for f, d in sorts],
            "isDefaultSort": False,
        }
    out = {
        "$schema": schema("visualContainer"),
        "name": _visual_name(tile.id),
        "position": place | {"z": z, "tabOrder": z},
        "visual": {
            "visualType": visual_type,
            "drillFilterOtherVisuals": True,
            "query": query,
            "visualContainerObjects": _title(tile.title or tile.id),
        },
    }
    if filters:
        out["filterConfig"] = {"filters": filters}
    return out


def _tile(spec: Spec, tile: Tile, place: dict, z: int) -> dict:
    if tile.kind in pbir_charts.ADVANCED:  # Week 12
        return _advanced_tile(spec, tile, place, z)
    parts = {m.id: m for m in spec.measures}
    dims = {d.id: d for d in spec.dimensions}
    names = dax_map.measure_names(spec)
    measures = [_measure(names[i]) for i in tile.measure_ids]
    state: dict = {}
    visual: dict = {"visualType": dax_map.tile_kinds()[tile.kind], "drillFilterOtherVisuals": True}
    filters = []
    if tile.kind == "kpi":
        state["Values"] = {"projections": [_projection(measures[0])]}
    else:
        dimension = dims[tile.dimension]
        grain = grain_of(dimension, DashboardState())
        category = _category(dimension, grain)
        order = sort_name(dimension, grain, has_value(parts[tile.measure_ids[0]]))
        if tile.kind == "table":
            state["Values"] = {"projections": [_projection(category), *map(_projection, measures)]}
        elif tile.kind in pbir_charts.ROLES:  # the Week 11 charts
            series = dims.get(tile.series)
            split = _category(series, grain_of(series, DashboardState())) if series else None
            fields = pbir_charts.order(tile, category, split, measures)
            for role, field in zip(pbir_charts.ROLES[tile.kind], fields):
                state[role] = {
                    "projections": [
                        {
                            **_projection(field),
                            **({"active": True} if role in ("Category", "Rows") else {}),
                        }
                    ]
                }
        else:
            state["Category"] = {"projections": [{**_projection(category), "active": True}]}
            state["Y"] = {"projections": [_projection(measures[0])]}
        sorts = {
            "value_desc": [(measures[0], "Descending"), (category, "Ascending")],
            "value_asc": [(measures[0], "Ascending"), (category, "Ascending")],
            "label_asc": [(category, "Ascending")],
            "label_desc": [(category, "Descending")],
        }[order]
        visual["query"] = {
            "queryState": state,
            "sortDefinition": {
                "sort": [{"field": f, "direction": d} for f, d in sorts],
                "isDefaultSort": False,
            },
        }
        if dimension.top:
            filters.append(_top_n(tile, dimension, category, measures[0], order == "value_asc"))
    if "query" not in visual:
        visual["query"] = {"queryState": state}
    if tile.rules:  # conditional formatting of a table or a matrix
        columns = {i: m for i, m in zip(tile.measure_ids, measures)}
        refs = {i: _projection(m)["queryRef"] for i, m in columns.items()}
        visual["objects"] = pbir_charts.objects(tile, columns, refs, COLORS)
    visual["visualContainerObjects"] = _title(tile.title or tile.id)
    out = {
        "$schema": schema("visualContainer"),
        "name": _visual_name(tile.id),
        "position": place | {"z": z, "tabOrder": z},
        "visual": visual,
    }
    if filters:
        out["filterConfig"] = {"filters": filters}
    return out


def _slicer(spec: Spec, f, place: dict, z: int) -> dict:
    if f.kind == "date":
        field, mode, title = _column(DATE_TABLE, "Date"), "Between", f.field
    else:
        field, mode, title = _column(TABLE, f.field), "Dropdown", f.field
    return {
        "$schema": schema("visualContainer"),
        "name": f"slicer_{_visual_name(f.id)}"[:50],
        "position": place | {"z": z, "tabOrder": z},
        "visual": {
            "visualType": "slicer",
            "query": {"queryState": {"Values": {"projections": [_projection(field)]}}},
            "objects": {"data": [{"properties": {"mode": _literal(mode)}}]},
            "visualContainerObjects": _title(title),
            "drillFilterOtherVisuals": True,
        },
    }


def _binds(spec: Spec, f, tile: Tile) -> bool:
    """Does the filter reach the tile? (the rule of state._binds, for the tiles an export can have)"""
    if f.applies_to is not None:
        return tile.id in f.applies_to
    if f.kind == "category":
        return True
    from backend.studio.spec import tile_date

    return tile_date(spec, tile) == f.field


def _interactions(spec: Spec, slicers: list[tuple], tiles: list[Tile]) -> list[dict]:
    """Every pair of visuals, written out. A slicer filters the tiles it applies to and nothing else.
    A bar or line filters every other tile (the clicked one only highlights); totals and tables are
    not selectable, so they filter nothing. Nothing filters a slicer."""
    out = []
    names = {t.id: _visual_name(t.id) for t in tiles}
    everyone = [*(n for n, _ in slicers), *names.values()]
    for slicer_name, f in slicers:
        for tile in tiles:
            kind = "DataFilter" if _binds(spec, f, tile) else "NoFilter"
            out.append({"source": slicer_name, "target": names[tile.id], "type": kind})
        for other, _ in slicers:
            if other != slicer_name:
                out.append({"source": slicer_name, "target": other, "type": "NoFilter"})
    for tile in tiles:
        for target in everyone:
            if target == names[tile.id]:
                continue
            is_slicer = target not in names.values()
            filters = tile.kind in SELECTABLE_KINDS and not is_slicer
            out.append(
                {
                    "source": names[tile.id],
                    "target": target,
                    "type": "DataFilter" if filters else "NoFilter",
                }
            )
    return out


def files(spec: Spec, title: str) -> dict[str, str]:
    """Path (inside the Report folder) -> JSON text."""
    slicers = [(f"slicer_{_visual_name(f.id)}"[:50], f) for f in spec.filters]
    top = BAND if slicers else 0
    places = {p.tile: p for p in spec.layout}
    rows = 0
    visuals = {}
    z = 0
    if slicers:
        width = max(200, min(320, (PAGE_WIDTH - GAP) / len(slicers) - GAP))
        for n, (_, f) in enumerate(slicers):
            place = {
                "x": GAP + n * (width + GAP),
                "y": GAP,
                "width": width,
                "height": BAND - 2 * GAP,
            }
            visuals[f"slicer_{_visual_name(f.id)}"[:50]] = _slicer(spec, f, place, z)
            z += 1
    for tile in spec.tiles:
        p = places.get(tile.id)
        if p is None:  # a tile with no place goes under the others
            p = type("P", (), {"x": 0, "y": rows, "w": 12, "h": 3})()
        place = {
            "x": p.x * COLUMN + GAP / 2,
            "y": top + p.y * ROW + GAP / 2,
            "width": p.w * COLUMN - GAP,
            "height": p.h * ROW - GAP,
        }
        rows = max(rows, p.y + p.h)
        visuals[_visual_name(tile.id)] = _tile(spec, tile, place, z)
        z += 1
    height = top + max(rows, 1) * ROW
    page = {
        "$schema": schema("page"),
        "name": PAGE_NAME,
        "displayName": title,
        "displayOption": "FitToPage",
        "height": height,
        "width": PAGE_WIDTH,
        "visualInteractions": _interactions(spec, slicers, list(spec.tiles)),
    }
    out = {
        "definition/version.json": {"$schema": schema("versionMetadata"), "version": "2.0.0"},
        "definition/report.json": {"$schema": schema("report"), "themeCollection": {}},
        "definition/pages/pages.json": {
            "$schema": schema("pagesMetadata"),
            "pageOrder": [PAGE_NAME],
            "activePageName": PAGE_NAME,
        },
        f"definition/pages/{PAGE_NAME}/page.json": page,
    }
    for name, visual in visuals.items():
        out[f"definition/pages/{PAGE_NAME}/visuals/{name}/visual.json"] = visual
    return {path: json.dumps(body, indent=2) + "\n" for path, body in out.items()}
