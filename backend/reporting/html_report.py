"""A report as one HTML file that opens offline: its script, styles and charts are all inside it."""

import html
import json
from datetime import date

from plotly.offline import get_plotlyjs

STYLE = """
body{font:15px/1.5 system-ui,sans-serif;color:#14261d;background:#f6f2e9;margin:0}
main{max-width:64rem;margin:0 auto;padding:2rem 1rem 4rem}
h1{font-size:1.75rem;margin:0}h2{font-size:1.25rem;margin:2.5rem 0 .5rem}h3{font-size:1rem;margin:1.5rem 0 .25rem}
.when{color:#4b5e52;margin:.25rem 0 0}.badge{font-size:.8rem;padding:.1rem .6rem;border-radius:.4rem;margin-left:.5rem;
background:#e1f0df;color:#12663f}.badge.fail,.badge.warn{background:#fffdf8;border:1px solid #ddd7c5;color:#14261d}
section{background:#fffdf8;border:1px solid #ddd7c5;border-radius:.75rem;padding:1rem 1.25rem;margin-top:1rem}
.warning{border:2px solid #12663f;border-radius:.5rem;padding:.75rem 1rem}.finding{font-size:1.15rem;font-weight:600}pre{white-space:pre-wrap;background:#f9f6ee;padding:1rem;border-radius:.5rem}
.scroll{overflow:auto;max-height:28rem}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th{position:sticky;top:0;background:#fffdf8;text-align:left;color:#4b5e52;border-bottom:1px solid #ddd7c5;padding:.4rem .6rem}
td{border-bottom:1px solid #ddd7c5;padding:.4rem .6rem}td.n{text-align:right}.chart{height:20rem;margin-top:.5rem}
"""

# Draws every figure in the file, in the report's light colours.
SCRIPT = """
const ink = '#14261d', line = '#ddd7c5';
for (const element of document.querySelectorAll('.chart')) {
  const figure = JSON.parse(document.getElementById(element.dataset.figure).textContent);
  const axis = {gridcolor: line, griddash: 'dash', zerolinecolor: line, linecolor: line, automargin: true};
  if (figure.data[0].type === 'heatmap') figure.data[0].colorscale = [[0, '#4b5e52'], [0.5, '#fffdf8'], [1, '#1f5c43']];
  for (const trace of figure.data) if (trace.type === 'bar') trace.marker = {...trace.marker, line: {color: '#fffdf8', width: 2}};
  const layout = {...figure.layout, title: undefined, xaxis: {...axis, ...figure.layout.xaxis},
    yaxis: {...axis, ...figure.layout.yaxis}, paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)',
    font: {color: ink, size: 12}, colorway: ['#2b6a49', '#14432f', '#528f69', '#8fb597'],
    margin: {l: 56, r: 16, t: 16, b: 48}, showlegend: false};
  if (element.dataset.kind === 'clusters') {  // told apart by shape as well as shade, with a key
    const shapes = ['circle', 'diamond', 'square', 'cross', 'triangle-up', 'x', 'star', 'hexagon'];
    figure.data.forEach((trace, i) => { trace.marker = {...trace.marker, size: 6, symbol: shapes[i % shapes.length]}; });
    layout.showlegend = true;
  }
  Plotly.newPlot(element, figure.data, layout, {showSendToCloud: false, displaylogo: false, responsive: true});
}
"""


def _escape(value) -> str:
    return html.escape(str(value), quote=True)


def _json(value) -> str:
    """JSON safe inside a script element: nothing in it can close the element or open a comment."""
    text = json.dumps(value, allow_nan=False)
    for character, code in (
        ("<", "\\u003c"),
        (">", "\\u003e"),
        ("&", "\\u0026"),
        ("\u2028", "\\u2028"),
        ("\u2029", "\\u2029"),
    ):
        text = text.replace(character, code)
    return text


def _cell(value) -> str:
    if value is None:
        return '<td class="n">–</td>'
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        shown = f"{value:,}" if isinstance(value, int) else f"{value:,.4g}"
        return f'<td class="n">{shown}</td>'
    return f"<td>{_escape(value)}</td>"


def _table(table: dict) -> str:
    title = f"<h3>{_escape(table['title'])}</h3>" if table.get("title") else ""
    head = "".join(f"<th>{_escape(name)}</th>" for name in table["columns"])
    body = "".join("<tr>" + "".join(_cell(v) for v in row) + "</tr>" for row in table["rows"])
    return f'{title}<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


RECOMPUTED = "Every figure was recomputed with pandas or scipy."


def render_html(
    title: str,
    subtitle: str,
    sections: list[dict],
    note: str = RECOMPUTED,
    before: str = "",
    after: str = "",
) -> str:
    """`sections`: [{title, status, tables, charts}], with an optional `label` for the badge. Every
    piece of text is escaped; `before` and `after` are HTML already built from escaped text."""
    figures, body = [], []
    for section in sections:
        label = (
            section.get("label")
            or {"pass": "figures checked", "warn": "nothing to check", "fail": "check failed"}[
                section["status"]
            ]
        )
        parts = [
            f'<h2>{_escape(section["title"])}<span class="badge {section["status"]}">{label}</span></h2>'
        ]
        if section.get("meaning"):
            parts.append(
                f'<p class="meaning"><strong>What this means.</strong> {_escape(section["meaning"])}</p>'
            )
        parts += [_table(table) for table in section["tables"]]
        for chart in section["charts"]:
            figures.append(
                f'<script type="application/json" id="fig{len(figures)}">{_json(chart["figure"])}</script>'
            )
            parts.append(
                f'<h3>{_escape(chart["title"])}</h3>'
                f'<div class="chart" data-figure="fig{len(figures) - 1}" data-kind="{_escape(chart.get("kind", ""))}" role="img" aria-label="{_escape(chart["title"])}"></div>'
            )
        body.append("<section>" + "".join(parts) + "</section>")
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{_escape(title)}</title><style>{STYLE}</style></head><body><main>"
        f'<h1>{_escape(title)}</h1><p class="when">{_escape(subtitle)}. Made by Prism on {date.today():%d %B %Y}. '
        f"{_escape(note)}</p>"
        + before
        + "".join(body)
        + after
        + "</main>"
        + "".join(figures)
        + f"<script>{get_plotlyjs()}</script><script>{SCRIPT}</script></body></html>"
    )


def render_answer(source: str, answer: dict) -> str:
    """One answer as it was shown: question, finding, tables, charts, method, code and check. The
    badge and note say what was really checked: not every SQL answer is recounted."""
    status = answer["validation"]
    sql = answer.get("tool") == "run_sql_query"
    label = None
    differ = (answer.get("checks") or {}).get("discrepancies")
    if sql:
        if differ:
            label = "recount did not match"
        elif status == "pass" and answer.get("checks"):
            label = "figures recounted"
        elif status == "pass":
            status, label = "warn", "not recounted"  # warn: the plain badge, not the green one
        else:
            label = {"warn": "no rows", "fail": "query did not run"}[status]
    elif differ:
        status = "fail"
    if answer.get("sections"):
        sections = answer["sections"]
    else:
        result = answer.get("result")
        shown = [result] if result and result["row_count"] and not answer.get("cleaning") else []
        sections = [
            {
                "title": "Result",
                "status": status,
                "label": label,
                "tables": shown + (answer.get("tables") or []),
                "charts": answer.get("charts") or [],
            }
        ]
    cut = [t for s in sections for t in s["tables"] if len(t["rows"]) < t.get("row_count", 0)]
    method = (
        f"<section><h2>Method</h2><p>{_escape(answer['method_citation'])}</p>"
        f"<h3>{'Query' if sql else 'Code'}</h3><pre>{_escape(answer['code'])}</pre>"
        f"<h3>Validation</h3><p>{_escape(answer['validation_note'])}</p>"
        + ("<p>Long tables show their first rows only, as on screen.</p>" if cut else "")
        + "</section>"
    )
    return render_html(
        answer["question"],
        source,
        sections,
        note="What was checked is stated under Validation.",
        before=(
            f'<p class="warning">{_escape(answer["warning"])}</p>' if answer.get("warning") else ""
        )
        + f'<p class="finding">{_escape(answer["finding"])}</p>',
        after=method,
    )
