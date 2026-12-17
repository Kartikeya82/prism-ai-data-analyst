"""A dashboard as one HTML file that opens offline (Studio plan, Week 6). Its script, styles and the
chart library are inside it; it asks nothing of the network.

Aggregated: the tiles as they show now (numbers, charts, tables, checks and how each is calculated),
plus a ready-made view for each value of every filter that has 20 or fewer values. Views are made one
filter at a time from the unfiltered dashboard; a combination of filters is not in the file, and date
ranges and the date grain are not offered (the file says so). No rows of the data are in it.

Include data: the same, with the rows that pass the filter bar and selections as a table, so that
anyone with the file can read every value in them. Refused above PRISM_STUDIO_EXPORT_MB (50).
"""

import os
from datetime import date

from plotly.offline import get_plotlyjs

from backend.reporting.html_report import _escape, _json
from backend.studio import invariants, runner, semantics
from backend.studio import state as states
from backend.studio.spec import Spec

LIMIT_MB = float(os.environ.get("PRISM_STUDIO_EXPORT_MB", "50"))
MAX_VALUES = 20  # a filter with more values than this gets no ready-made views
MAX_VIEWS = 60  # in all, so that making a file stays a matter of a minute or two
KEEP = (
    "tile_id",
    "kind",
    "title",
    "status",
    "level",
    "checks",
    "error",
    "method",
    "note",
    "notes",
    "value",
    "rows",
    "display",
    "reasons",
    "empty",
    "columns",
    "highlight",
    # the Week 11 charts
    "styles",
    "categories",
    "series",
    "totals",
    "shares",
    "share_display",
    "parts",
    "names",
    "bins",
    "axis_title",
    "measure",
    "row_labels",
    "column_labels",
    "cells",
    "points",
    "x_display",
    "y_display",
    "x_title",
    "y_title",
    "sampled",
    # the advanced charts (Week 12)
    "steps",
    "stages",
    "tree",
    "panel_kind",
    "target",
    "target_display",
    "target_name",
    "reach",
    "reach_display",
    "axis",
    "boxes",
    "field",
    "targets",
    "actual_name",
)
READABLE = "Anyone who has this file can read every value in these rows. Share it only with people who may see them."


class ExportRefused(ValueError):
    pass


def _row_conditions(spec: Spec, state: states.DashboardState) -> list:
    """What the filter bar and the selections leave in: every filter (whatever tiles it is bound to)."""
    found = []
    for f in spec.filters:
        value = state.filters.get(f.id)
        if isinstance(value, states.DateRange) and (value.start or value.end):
            found.append(states.Condition(f.field, start=value.start, end=value.end))
        elif isinstance(value, list) and value:
            found.append(states.Condition(f.field, values=tuple(value)))
    dimensions = {d.id: d for d in spec.dimensions}
    for tile in spec.tiles:
        picked = state.selections.get(tile.id)
        if picked and tile.dimension:
            d = dimensions[tile.dimension]
            grain = (state.grain or d.grain) if d.grain else None
            found.append(states.Condition(d.field, values=tuple(picked), grain=grain))
    return found


def rows_for(record: dict, version: str, spec: Spec, state: states.DashboardState) -> dict:
    """{"columns", "rows", "bytes"} for the rows that pass, or ExportRefused with a sentence."""
    frame = invariants.load_frame(record, version)
    if frame is None:
        raise ExportRefused(
            "The data cannot be read here to embed its rows (it is not a local file, or it is larger than "
            f"{invariants.RECOUNT_MB:g} MB)."
        )
    kept = frame[invariants.mask(frame, spec, _row_conditions(spec, state))]
    sample = kept.head(200).to_json(orient="values", date_format="iso", date_unit="s")
    estimate = len(sample) / max(1, min(200, len(kept))) * len(kept) if len(kept) else 0
    if estimate > LIMIT_MB * 1024 * 1024 * 1.5:  # not worth building: far over the limit
        return {
            "columns": list(kept.columns),
            "rows": len(kept),
            "bytes": int(estimate),
            "data": None,
        }
    text = kept.to_json(orient="values", date_format="iso", date_unit="s")
    return {"columns": list(kept.columns), "rows": len(kept), "bytes": len(text), "data": text}


def _compact(run: dict) -> dict:
    return {tid: {k: v for k, v in tile.items() if k in KEEP} for tid, tile in run["tiles"].items()}


def _options(spec: Spec, filter_, source: dict, engine_run) -> list[str] | None:
    """The values of a category filter, or None when there are more than MAX_VALUES."""
    got = engine_run(semantics.options_sql(spec, filter_), source)["rows"]
    values = [row[0] for row in got]
    return values if 0 < len(values) <= MAX_VALUES else None


def plan_views(spec: Spec, choices: dict[str, list[str] | None]) -> tuple[list[tuple], list[dict]]:
    """Which ready-made views to make, and the filters that get none, with the reason shown for each."""
    views, off = [], []
    for f in spec.filters:
        if f.kind == "date":
            off.append({"filter": f.id, "reason": "Date ranges need the live dashboard."})
        elif choices.get(f.id) is None:
            off.append(
                {
                    "filter": f.id,
                    "reason": f"More than {MAX_VALUES} values: use the live dashboard.",
                }
            )
        elif len(views) + len(choices[f.id]) > MAX_VIEWS:
            off.append(
                {"filter": f.id, "reason": "Too many views for one file: use the live dashboard."}
            )
        else:
            views += [(f.id, v) for v in choices[f.id]]
    return views, off


def contents(mode: str, views: int, off: list[dict], rows: dict | None, spec: Spec) -> dict:
    """What the export dialog states: the mode, what is inside, and the warning for rows."""
    inside = [
        "Every tile as it shows now: numbers, charts and tables, with the checks and how each is calculated.",
        (
            f"{views} ready-made views, one for each value of the filters that have {MAX_VALUES} or fewer values."
            if views
            else "No ready-made filter views."
        ),
        "The names of the columns the dashboard uses, and the values that appear in its groups (such as region names).",
    ]
    if rows is None:
        inside.append("No rows of the data.")
    else:
        inside.append(f"{rows['rows']:,} rows of the data, as filtered now, as a table.")
    return {
        "mode": mode,
        "contains": inside,
        "views": views,
        "unavailable": [
            {**o, "field": next(f.field for f in spec.filters if f.id == o["filter"])} for o in off
        ],
        "rows": None if rows is None else rows["rows"],
        "megabytes": None if rows is None else round(rows["bytes"] / 1024 / 1024, 2),
        "limit_megabytes": LIMIT_MB,
        "warning": None if rows is None else READABLE,
        "allowed": rows is None
        or rows["data"] is not None
        and rows["bytes"] <= LIMIT_MB * 1024 * 1024,
    }


def collect(
    spec: Spec,
    state,
    source: dict,
    version: str,
    engine: str,
    views: list[tuple],
    prefer: str = "auto",
) -> dict:
    """The run for the state as exported, the unfiltered run, and one run per ready-made view."""
    out = {"exported": _compact(runner.execute(spec, state, source, version, engine, prefer))}
    if state != states.DashboardState():
        out["all"] = _compact(
            runner.execute(spec, states.DashboardState(), source, version, engine, prefer)
        )
    for filter_id, value in views:
        shown = states.DashboardState(filters={filter_id: [value]})
        out[f"{filter_id}\u0000{value}"] = _compact(
            runner.execute(spec, shown, source, version, engine, prefer)
        )
    return out


STYLE = """
body{font:15px/1.5 system-ui,sans-serif;color:#14261d;background:#f6f2e9;margin:0}
main{max-width:76rem;margin:0 auto;padding:1.5rem 1rem 4rem}h1{font-size:1.6rem;margin:0}
.meta{color:#4b5e52;margin:.25rem 0 1rem}.bar{display:flex;flex-wrap:wrap;gap:.75rem;align-items:end;margin:.5rem 0 1rem}
label{display:grid;gap:.15rem;font-size:.85rem;color:#4b5e52}select,button{font:inherit;padding:.3rem .5rem;border:1px solid #ddd7c5;
border-radius:.4rem;background:#fffdf8;color:#14261d}select:disabled{opacity:.6}.why{font-size:.75rem;max-width:14rem}
.grid{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));grid-auto-rows:88px;gap:12px}
.tile{background:#fffdf8;border:1px solid #ddd7c5;border-radius:.75rem;padding:.75rem 1rem;display:flex;flex-direction:column;min-width:0;overflow:hidden}
.tile h2{font-size:.9rem;margin:0 0 .4rem}.body{flex:1;min-height:0;overflow:auto}.kpi{font-size:2.2rem;font-weight:600;font-variant-numeric:tabular-nums}
.small{font-size:.75rem;color:#4b5e52}.chart{height:100%;min-height:9rem}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;font-size:.85rem}
th{text-align:left;color:#4b5e52;border-bottom:1px solid #ddd7c5;padding:.3rem .5rem;position:sticky;top:0;background:#fffdf8}
td{border-bottom:1px solid #ddd7c5;padding:.3rem .5rem}td.n{text-align:right}details{margin-top:.3rem}summary{cursor:pointer}
.data{margin-top:1.5rem}.warn{border:2px solid #12663f;border-radius:.5rem;padding:.6rem .9rem;margin:.5rem 0}
"""

SCRIPT = """
const data = JSON.parse(document.getElementById('studio-data').textContent);
const ink = '#14261d', line = '#ddd7c5';
const h = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) { if (k === 'style') e.style.cssText = v; else if (k === 'class') e.className = v; else e.setAttribute(k, v); }
  for (const k of kids.flat()) if (k != null) e.append(k.nodeType ? k : document.createTextNode(String(k)));
  return e;
};
const grid = document.getElementById('grid');
const chosen = {};  // filter id -> the value picked
let key = 'exported';
const viewKey = () => { const f = Object.keys(chosen).find((k) => chosen[k]); return f ? f + '\\u0000' + chosen[f] : null; };

function figure(t) {
  const x = (t.rows || []).map((r) => String(r[0])), y = (t.rows || []).map((r) => r[1]);
  const hover = (t.reasons || []).map((why, i) => why || t.display[i]);
  const common = {x, y, text: t.display, hovertext: hover, hoverinfo: 'text+x'};
  const trace = t.kind === 'line'
    ? {...common, type: 'scatter', mode: 'lines+markers', connectgaps: false, marker: {size: 8, color: '#2b6a49'}, line: {color: '#2b6a49'}}
    : {...common, type: 'bar', textposition: 'auto', marker: {color: '#2b6a49', line: {color: '#fffdf8', width: 2}}};
  const axis = {gridcolor: line, griddash: 'dash', zerolinecolor: line, linecolor: line, automargin: true};
  return {data: [trace], layout: {xaxis: {...axis, type: 'category'}, yaxis: axis, paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)',
    font: {color: ink, size: 12}, margin: {l: 56, r: 16, t: 8, b: 48}, showlegend: false, bargap: 0.25}};
}

const shades = ['#2b6a49', '#6fa383', '#1f4d36', '#a9c9b6'];
const base = (t, data, layout) => {
  const axis = {gridcolor: line, griddash: 'dash', zerolinecolor: line, linecolor: line, automargin: true};
  return {data, layout: {xaxis: {...axis, type: 'category'}, yaxis: axis, paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)',
    font: {color: ink, size: 12}, margin: {l: 56, r: 16, t: 8, b: 48}, showlegend: false, bargap: 0.25, colorway: shades, ...layout}};
};
function chartFigure(t) {
  const x = (t.rows || []).map((r) => String(r[0]));
  if (t.kind === 'stacked_bar' || t.kind === 'stacked_bar_100') {
    const percent = t.kind === 'stacked_bar_100';
    return base(t, t.series.map((s) => ({type: 'bar', name: s.label, x: t.categories, y: percent ? s.shares : s.values, text: s.display, hoverinfo: 'text+x',
      hovertext: t.categories.map((c, j) => s.label + ': ' + s.display[j])})), {barmode: 'stack', showlegend: true, yaxis: percent ? {tickformat: '.0%', range: [0, 1]} : {}});
  }
  if (t.kind === 'stacked_area') return base(t, t.series.map((s) => ({type: 'scatter', mode: 'lines', stackgroup: 'one', name: s.label, x: t.categories, y: s.values, text: s.display, hoverinfo: 'text+x'})), {showlegend: true});
  if (t.kind === 'area') return base(t, [{type: 'scatter', mode: 'lines', fill: 'tozeroy', x, y: (t.rows || []).map((r) => r[1]), text: t.display, hoverinfo: 'text+x', connectgaps: false}], {});
  if (t.kind === 'combo') {
    const rows = t.rows || [];
    return base(t, [{type: 'bar', name: t.names[0], x, y: rows.map((r) => r[1]), text: t.display.map((r) => r[1]), hoverinfo: 'text+x'},
      {type: 'scatter', mode: 'lines+markers', name: t.names[1], yaxis: 'y2', x, y: rows.map((r) => r[2]), text: t.display.map((r) => r[2]), hoverinfo: 'text+x'}],
      {showlegend: true, yaxis2: {overlaying: 'y', side: 'right', showgrid: false, title: {text: t.names[1]}}, yaxis: {title: {text: t.names[0]}}});
  }
  if (t.kind === 'pie' || t.kind === 'donut') return base(t, [{type: 'pie', labels: x, values: (t.rows || []).map((r) => r[1]), hole: t.kind === 'donut' ? 0.55 : 0, sort: false, text: t.share_display, textinfo: 'label+text', hoverinfo: 'label+text'}], {showlegend: true});
  if (t.kind === 'histogram') return base(t, [{type: 'bar', x: t.bins.map((b) => (b.low + b.high) / 2), y: t.bins.map((b) => b.count), width: t.bins.map((b) => b.high - b.low), hovertext: t.bins.map((b) => b.label + ': ' + b.count), hoverinfo: 'text'}],
    {bargap: 0.04, xaxis: {title: {text: t.axis_title}}});
  if (t.kind === 'heatmap') return base(t, [{type: 'heatmap', x: t.column_labels, y: t.row_labels, z: t.cells, text: t.display, texttemplate: '%{text}', hoverongaps: false, colorscale: [[0, '#eef3ee'], [1, '#2b6a49']]}], {yaxis: {type: 'category', autorange: 'reversed'}});
  if (t.kind === 'scatter') return base(t, [{type: 'scatter', mode: 'markers', x: t.points.map((p) => p[1]), y: t.points.map((p) => p[2]), hovertext: t.points.map((p, i) => p[0] + ': ' + t.x_display[i] + ', ' + t.y_display[i]), hoverinfo: 'text', marker: {size: 7, opacity: 0.7, color: '#2b6a49'}}],
    {xaxis: {title: {text: t.x_title}}, yaxis: {title: {text: t.y_title}}});
  return advanced(t) || figure(t);
}
// The Week 12 charts. This file carries the whole Plotly library, so these use its own waterfall, funnel,
// treemap, gauge and Sankey traces; the app draws the same numbers from bars and shapes.
function advanced(t) {
  if (t.kind === 'waterfall') {
    return base(t, [{type: 'waterfall', x: t.steps.map((s) => s.label), y: t.steps.map((s) => s.value), text: t.steps.map((s) => s.display), textposition: 'outside', hoverinfo: 'x+text',
      measure: t.steps.map((s, i) => s.kind === 'step' ? 'relative' : (i ? 'total' : 'absolute')), connector: {line: {color: line}},
      increasing: {marker: {color: '#2b6a49'}}, decreasing: {marker: {color: '#a9c9b6'}}, totals: {marker: {color: '#14432f'}}}], {});
  }
  if (t.kind === 'funnel') {
    return base(t, [{type: 'funnel', y: t.stages.map((s) => s.label), x: t.stages.map((s) => s.value || 0), textinfo: 'text', hoverinfo: 'y+text', marker: {color: '#528f69'},
      text: t.stages.map((s, i) => i ? s.display + ' (' + s.of_first_display + ' of first)' : s.display)}],
      {xaxis: {showgrid: false, zeroline: false}, yaxis: {type: 'category', autorange: 'reversed', automargin: true}});
  }
  if (t.kind === 'treemap') {
    return base(t, [{type: 'treemap', labels: t.tree.map((p) => p.label), parents: t.tree.map(() => ''), values: t.tree.map((p) => p.value), textinfo: 'label+text', hoverinfo: 'label+text',
      text: t.tree.map((p) => p.display + ' (' + p.share_display + ')'), marker: {colors: t.tree.map((p) => p.groups ? '#ddd7c5' : '#8fb597')}}], {margin: {l: 4, r: 4, t: 4, b: 4}});
  }
  if (t.kind === 'gauge') {
    return base(t, [{type: 'indicator', mode: 'gauge', value: t.value, title: {text: t.display + '<br><span style="font-size:0.7em">Target ' + t.target_display + ', ' + t.reach_display + ' reached</span>'},
      gauge: {axis: {range: t.axis}, bar: {color: '#2b6a49'}, bgcolor: '#ddd7c5', borderwidth: 0, threshold: {line: {color: ink, width: 4}, thickness: 0.8, value: t.target}}}], {margin: {l: 24, r: 24, t: 80, b: 8}});
  }
  if (t.kind === 'box_plot') {
    return base(t, [{type: 'box', x: t.boxes.map((b) => b.label), lowerfence: t.boxes.map((b) => b.min), q1: t.boxes.map((b) => b.q1), median: t.boxes.map((b) => b.median), q3: t.boxes.map((b) => b.q3),
      upperfence: t.boxes.map((b) => b.max), mean: t.boxes.map((b) => b.mean), boxmean: true, marker: {color: '#2b6a49'}, fillcolor: '#8fb597', line: {color: '#2b6a49'},
      hovertext: t.boxes.map((b) => b.label + ' (' + b.n + ' rows): lowest ' + b.display.min + ', quartiles ' + b.display.q1 + ' / ' + b.display.median + ' / ' + b.display.q3 + ', highest ' + b.display.max + ', mean ' + b.display.mean), hoverinfo: 'text'}],
      {yaxis: {title: {text: t.field}}});
  }
  if (t.kind === 'bullet') {
    const labels = t.rows.map((r) => String(r[0])), actual = t.rows.map((r) => r[1]);
    const hover = labels.map((l, i) => l + ': ' + t.display[i][1] + '; target ' + t.target_display[i] + '; ' + t.reach_display[i] + ' reached');
    return base(t, [{type: 'bar', orientation: 'h', y: labels, x: t.targets.map((g, i) => Math.max(g, actual[i] || 0) * 1.25), width: 0.7, marker: {color: line}, hoverinfo: 'skip'},
      {type: 'bar', orientation: 'h', y: labels, x: actual, width: 0.3, text: t.display.map((r) => r[1]), textposition: 'outside', cliponaxis: false, hovertext: hover, hoverinfo: 'text', marker: {color: '#2b6a49'}},
      {type: 'scatter', mode: 'markers', y: labels, x: t.targets, marker: {symbol: 'line-ns', size: 24, line: {color: ink, width: 3}}, hovertext: hover, hoverinfo: 'text'}],
      {barmode: 'overlay', yaxis: {type: 'category', autorange: 'reversed', automargin: true}, xaxis: {zeroline: false}});
  }
  if (t.kind === 'sankey') {
    const left = t.categories, right = t.series.map((s) => s.label), source = [], target = [], value = [], label = [];
    t.series.forEach((s, j) => left.forEach((name, i) => { if (s.values[i]) { source.push(i); target.push(left.length + j); value.push(s.values[i]); label.push(name + ' to ' + s.label + ': ' + s.display[i]); } }));
    return {data: [{type: 'sankey', node: {label: left.concat(right), pad: 14, thickness: 14, color: '#2b6a49'}, link: {source, target, value, label, color: 'rgba(82,143,105,0.4)'}}],
      layout: {paper_bgcolor: 'rgba(0,0,0,0)', font: {color: ink, size: 12}, margin: {l: 8, r: 8, t: 8, b: 8}}};
  }
  if (t.kind === 'small_multiples') {
    const panels = t.series, columns = Math.min(Math.max(panels.length, 1), 4), rows = Math.ceil(panels.length / columns);
    const gx = 0.07, gy = 0.1, w = (1 - (columns - 1) * gx) / columns, hgt = (1 - (rows - 1) * gy) / rows, band = Math.min(0.18 * hgt, 0.08);
    const all = panels.flatMap((p) => p.values).filter((v) => v != null);
    const range = all.length ? [Math.min(0, ...all), Math.max(0, ...all) * 1.08 || 1] : undefined;
    const axis = {gridcolor: line, griddash: 'dash', zerolinecolor: line, linecolor: line};
    const layout = {paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)', font: {color: ink, size: 12}, margin: {l: 40, r: 8, t: 8, b: 32}, showlegend: false, bargap: 0.25, annotations: []};
    const data = panels.map((p, i) => {
      const c = i % columns, r = Math.floor(i / columns), left = c * (w + gx), top = 1 - r * (hgt + gy), n = i ? i + 1 : '';
      layout['xaxis' + n] = {...axis, domain: [left, left + w], anchor: 'y' + n, type: 'category', nticks: 4, tickangle: 0, tickfont: {size: 9}};
      layout['yaxis' + n] = {...axis, domain: [top - hgt, top - band], anchor: 'x' + n, range, showticklabels: c === 0, tickfont: {size: 9}};
      layout.annotations.push({x: left + w / 2, y: top, xref: 'paper', yref: 'paper', xanchor: 'center', yanchor: 'top', text: p.label, showarrow: false, font: {size: 11}});
      const common = {x: t.categories, y: p.values, xaxis: 'x' + n, yaxis: 'y' + n, name: p.label, hovertext: t.categories.map((cat, j) => p.label + ', ' + cat + ': ' + p.display[j]), hoverinfo: 'text'};
      return t.panel_kind === 'line' ? {type: 'scatter', mode: 'lines', connectgaps: false, line: {color: '#2b6a49'}, ...common} : {type: 'bar', marker: {color: '#2b6a49'}, ...common};
    });
    return {data, layout};
  }
  return null;
}
const styleOf = (s) => !s ? '' : (s.background ? 'background:' + s.background + ';color:' + ink + ';' : '') +
  (s.bar != null ? 'background-image:linear-gradient(90deg,' + s.bar_color + ' ' + (s.bar * 100) + '%,transparent ' + (s.bar * 100) + '%);color:' + ink + ';' : '');

function how(t) {
  const checks = t.checks && t.checks.length
    ? h('ul', {}, t.checks.map((c) => h('li', {}, (c.ok ? 'Passed: ' : 'Failed: ') + c.name + '. ' + c.detail))) : 'No check applies to this tile.';
  return h('details', {}, h('summary', {}, 'How this is calculated'), h('p', {class: 'small'}, t.method || ''), checks);
}

function body(t) {
  if (!t) return h('p', {class: 'small'}, 'Not in this view.');
  if (t.status === 'failed') return h('p', {}, t.error);
  if (t.empty) return h('div', {}, h('p', {}, t.empty.message), h('ul', {}, t.empty.active.map((a) => h('li', {}, a))));
  if (t.kind === 'kpi') return h('div', {}, h('div', {class: 'kpi'}, t.display), t.note ? h('p', {class: 'small'}, t.note) : null);
  if (t.kind === 'table') {
    return h('div', {}, h('table', {}, h('thead', {}, h('tr', {}, t.columns.map((c) => h('th', {}, c.title)))),
      h('tbody', {}, t.display.map((row, r) => h('tr', {}, row.map((v, i) => h('td', {class: i ? 'n' : '', style: styleOf(t.styles && t.styles[r] && t.styles[r][i])}, v)))))), (t.notes || []).map((n) => h('p', {class: 'small'}, n)));
  }
  if (t.kind === 'matrix') {
    if (!t.row_labels) return h('p', {class: 'small'}, t.note || '');
    return h('div', {}, h('table', {}, h('thead', {}, h('tr', {}, h('th', {}, t.measure), t.column_labels.map((c) => h('th', {}, c)))),
      h('tbody', {}, t.row_labels.map((label, r) => h('tr', {}, h('th', {}, label), t.display[r].map((v, i) => h('td', {class: 'n', style: styleOf(t.styles && t.styles[r] && t.styles[r][i])}, v)))))), (t.notes || []).map((n) => h('p', {class: 'small'}, n)));
  }
  const drawn = {area: 'rows', combo: 'rows', pie: 'rows', donut: 'rows', bar: 'rows', line: 'rows', stacked_bar: 'categories', stacked_bar_100: 'categories', stacked_area: 'categories', histogram: 'bins', heatmap: 'cells', scatter: 'points',
    waterfall: 'steps', funnel: 'stages', treemap: 'tree', small_multiples: 'series', gauge: 'axis', box_plot: 'boxes', bullet: 'targets', sankey: 'series'};
  if (!t[drawn[t.kind]]) return h('p', {class: 'small'}, t.note || 'Nothing to draw.');  // n/a: the note says why
  const chart = h('div', {class: 'chart', role: 'img', 'aria-label': t.title});
  setTimeout(() => { const f = chartFigure(t); Plotly.newPlot(chart, f.data, f.layout, {displaylogo: false, responsive: true, showSendToCloud: false}); });
  return chart;
}

function render() {
  const tiles = data.views[key];
  grid.replaceChildren(...data.spec.tiles.map((spec) => {
    const p = data.spec.layout.find((l) => l.tile === spec.id) || {x: 0, y: 0, w: 6, h: 3};
    const t = tiles[spec.id];
    return h('section', {class: 'tile', style: `grid-column:${p.x + 1}/span ${p.w};grid-row:${p.y + 1}/span ${p.h}`},
      h('h2', {}, spec.title || spec.id), h('div', {class: 'body'}, body(t)),
      t && t.status !== 'failed' ? h('div', {class: 'small'}, t.level, how(t)) : null);
  }));
  document.getElementById('which').textContent = key === 'exported' ? data.exported_with
    : key === 'all' ? 'No filters. Other filters are not combined with these views.'
    : 'One filter at a time: ' + (([id, value]) => data.filters.find((f) => f.id === id).field + ' = ' + value)(key.split('\\u0000')) + '. Other filters are not combined with it.';
}

const bar = document.getElementById('bar');
for (const f of data.filters) {
  const select = h('select', {id: 'f-' + f.id, 'aria-label': f.field});
  if (f.values) {
    select.append(h('option', {value: ''}, 'All'), ...f.values.map((v) => h('option', {value: v}, v)));
    select.addEventListener('change', () => {
      for (const o of data.filters) if (o.id !== f.id) { const s = document.getElementById('f-' + o.id); if (s && !s.disabled) s.value = ''; }
      for (const k of Object.keys(chosen)) delete chosen[k];
      if (select.value) chosen[f.id] = select.value;
      key = viewKey() || (data.views.all ? 'all' : 'exported');
      render();
    });
    bar.append(h('label', {}, f.field, select));
  } else {
    select.disabled = true;
    select.append(h('option', {}, 'Not in this file'));
    bar.append(h('label', {}, f.field, select, h('span', {class: 'why'}, f.reason)));
  }
}
const back = h('button', {type: 'button'}, 'Back to the exported view');
back.addEventListener('click', () => { key = 'exported'; for (const k of Object.keys(chosen)) delete chosen[k]; for (const s of bar.querySelectorAll('select')) if (!s.disabled) s.value = ''; render(); });
bar.append(back);
render();

const rowsEl = document.getElementById('studio-rows');
if (rowsEl) {
  const rows = JSON.parse(rowsEl.textContent), columns = data.row_columns, section = document.getElementById('rows');
  const tbody = h('tbody'); let shown = 0;
  const more = h('button', {type: 'button'}, 'Show 200 more rows');
  const next = () => { for (const r of rows.slice(shown, shown + 200)) tbody.append(h('tr', {}, r.map((v) => h('td', {}, v == null ? '' : v)))); shown += 200; more.hidden = shown >= rows.length; };
  more.addEventListener('click', next);
  section.append(h('div', {class: 'body', style: 'max-height:28rem;overflow:auto'}, h('table', {}, h('thead', {}, h('tr', {}, columns.map((c) => h('th', {}, c)))), tbody)), more);
  next();
}
"""


def render(
    title: str,
    spec: Spec,
    views: dict,
    filters: list[dict],
    exported_with: str,
    engine: str,
    version: str,
    rows: dict | None = None,
) -> str:
    """The file. Every piece of text from the data or the spec is set as text by the script or escaped here."""
    payload = {
        "spec": {
            "tiles": [{"id": t.id, "title": t.title} for t in spec.tiles],
            "layout": [p.model_dump() for p in spec.layout],
        },
        "views": views,
        "filters": filters,
        "exported_with": exported_with,
        "row_columns": rows["columns"] if rows else None,
    }
    mode = "with the rows of the data" if rows else "without the rows of the data"
    rows_html = ""
    if rows:
        rows_html = (
            f'<section class="data" id="rows"><h2>Data ({rows["rows"]:,} rows)</h2>'
            f'<p class="warn">{_escape(READABLE)}</p></section>'
            f'<script type="application/json" id="studio-rows">{rows["data"].replace("<", "\\u003c")}</script>'
        )
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{_escape(title)}</title><style>{STYLE}</style></head><body><main>"
        f"<h1>{_escape(title)}</h1>"
        f'<p class="meta">Exported from Prism Studio on {date.today():%d %B %Y}, {mode}. '
        f"Data version {_escape(version)}, run on {_escape(engine)}. This file works offline.</p>"
        '<p class="meta" id="which"></p><div class="bar" id="bar"></div><div class="grid" id="grid"></div>'
        f"{rows_html}</main>"
        f'<script type="application/json" id="studio-data">{_json(payload)}</script>'
        f"<script>{get_plotlyjs()}</script><script>{SCRIPT}</script></body></html>"
    )


def filters_listing(spec: Spec, choices: dict, off: list[dict]) -> list[dict]:
    """What the page needs to draw the filter selects: values, or the reason a filter is off."""
    why = {o["filter"]: o["reason"] for o in off}
    return [
        {
            "id": f.id,
            "field": f.field,
            **({"reason": why[f.id]} if f.id in why else {"values": choices[f.id]}),
        }
        for f in spec.filters
    ]


def describe_state(spec: Spec, state: states.DashboardState) -> str:
    said = []
    for f in spec.filters:
        value = state.filters.get(f.id)
        if isinstance(value, states.DateRange) and (value.start or value.end):
            said.append(f"{f.field}: {value.start or '…'} to {value.end or '…'}")
        elif isinstance(value, list) and value:
            said.append(f"{f.field}: {', '.join(value)}")
    for tile_id, picked in state.selections.items():
        said.append(
            f"{next(t.title or t.id for t in spec.tiles if t.id == tile_id)}: {', '.join(picked)}"
        )
    return "Exported as it was on screen" + (
        f" ({'; '.join(said)})." if said else ", with no filters."
    )
