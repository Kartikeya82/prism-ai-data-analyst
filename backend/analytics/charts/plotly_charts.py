"""Charts as Plotly figures made of plain lists, so that each can be read and checked.

Colours and fonts are left to whoever draws them. Plotly reads text as limited HTML, so every
name taken from the data is escaped.
"""

import html
import math
from typing import Literal, TypedDict

import numpy as np
import pandas as pd

from backend.analytics.eda.correlation import correlation_matrix
from backend.analytics.eda.describe import numbers
from backend.analytics.eda.distribution import numeric_column
from backend.data.schema import column_type

MAX_POINTS = 5000
MAX_GROUPS = 30
MAX_COLOURS = 10
KDE_POINTS = 200


class Chart(TypedDict):
    kind: Literal[
        "histogram",
        "box",
        "scatter",
        "heatmap",
        "bar",
        "line",
        "contingency",
        "residuals",
        "qq",
        "scale_location",
        "comparison",
        "importance",
        "shap_bar",
        "shap_beeswarm",
        "shap_force",
        "confusion",
        "roc",
        "actual_vs_predicted",
        "clusters",
        "silhouette",
        "forecast",
        "series",
        "acf",
    ]
    title: str
    figure: dict  # {"data": [...], "layout": {...}}
    validation: dict  # a ValidationResult, added by the verifier


def text(value) -> str:
    return html.escape(str(value), quote=False)


def _chart(kind: str, title: str, data: list, x: str | None = None, y: str | None = None) -> dict:
    layout = {"title": {"text": text(title)}}
    if x is not None:
        layout["xaxis"] = {"title": {"text": text(x)}}
    if y is not None:
        layout["yaxis"] = {"title": {"text": text(y)}}
    return {"kind": kind, "title": title, "figure": {"data": data, "layout": layout}}


def plot_histogram(frame: pd.DataFrame, column: str, bins: int = 30, kde: bool = True) -> dict:
    values = numbers(numeric_column(frame, column).dropna())
    values = values[np.isfinite(values)]
    counts, edges = np.histogram(values, bins=bins)
    data = [
        {
            "type": "bar",
            "name": "count",
            "x": ((edges[:-1] + edges[1:]) / 2).tolist(),
            "y": counts.tolist(),
            "width": np.diff(edges).tolist(),
            "customdata": [
                [low, high] for low, high in zip(edges[:-1].tolist(), edges[1:].tolist())
            ],
            "hovertemplate": "%{customdata[0]:,.2f} to %{customdata[1]:,.2f}<br>%{y:,} values<extra></extra>",
        }
    ]
    if kde and len(values) > 1 and values.min() != values.max():
        grid = np.linspace(values.min(), values.max(), KDE_POINTS)
        # Scott's rule. Taken a few grid points at a time, to keep memory small.
        width = values.std(ddof=1) * len(values) ** -0.2
        density = np.concatenate(
            [
                np.exp(-0.5 * ((part[:, None] - values) / width) ** 2).sum(axis=1)
                for part in np.array_split(grid, 20)
            ]
        ) / (len(values) * width * math.sqrt(2 * math.pi))
        data.append(
            {
                "type": "scatter",
                "mode": "lines",
                "name": "density",
                "x": grid.tolist(),
                "y": (density * len(values) * (edges[1] - edges[0])).tolist(),
                "hovertemplate": "%{x:,.2f}<br>density, as a count: %{y:,.1f}<extra></extra>",
            }
        )
    chart = _chart("histogram", f"Distribution of {column}", data, column, "Count")
    chart["figure"]["layout"].update(showlegend=False, bargap=0)
    return chart


def plot_boxplot(frame: pd.DataFrame, column: str, group_by: str | None = None) -> dict:
    values = numeric_column(frame, column)
    if group_by is None:
        groups = [(column, values)]
    else:
        keys = frame[group_by].dropna().astype(str)
        names = sorted(keys.unique())[:MAX_GROUPS]
        groups = [(name, values[frame[group_by].astype(str) == name]) for name in names]
    box = {key: [] for key in ("x", "q1", "median", "q3", "lowerfence", "upperfence")}
    outliers = 0
    for name, group in groups:
        present = numbers(group.dropna())
        present = present[np.isfinite(present)]
        if not len(present):
            continue
        q1, median, q3 = np.percentile(present, [25, 50, 75]).tolist()
        inside = present[(present >= q1 - 1.5 * (q3 - q1)) & (present <= q3 + 1.5 * (q3 - q1))]
        outliers += len(present) - len(inside)
        figures = (text(name), q1, median, q3, float(inside.min()), float(inside.max()))
        for key, figure in zip(box, figures):
            box[key].append(figure)
    data = [{"type": "box", "name": text(column), "boxpoints": False, **box}]
    title = f"Spread of {column}" + (f" by {group_by}" if group_by else "")
    if outliers:
        title += f" ({outliers:,} outliers beyond the whiskers, not drawn)"
    return _chart("box", title, data, group_by or "", column)


def plot_scatter(
    frame: pd.DataFrame, x: str, y: str, color: str | None = None, line: bool = True
) -> dict:
    a, b = numbers(numeric_column(frame, x)), numbers(numeric_column(frame, y))
    rows = np.flatnonzero(np.isfinite(a) & np.isfinite(b))
    # Every k-th row rather than a random sample, so the same file always draws the same points.
    shown = rows[:: max(1, math.ceil(len(rows) / MAX_POINTS))]
    keys = None if color is None else frame[color].astype(str).to_numpy()
    names = [None] if keys is None else sorted(set(keys[shown]))
    if len(names) > MAX_COLOURS:
        raise ValueError(f"'{color}' has too many values to colour by.")
    data = []
    for name in names:
        part = shown if name is None else shown[keys[shown] == name]
        data.append(
            {
                "type": "scatter",
                "mode": "markers",
                "name": "rows" if name is None else text(name),
                "x": a[part].tolist(),
                "y": b[part].tolist(),
                "marker": {"size": 4, "opacity": 0.5},
            }
        )
    if line and len(rows) > 1 and a[rows].min() != a[rows].max():
        slope, intercept = np.polyfit(a[rows], b[rows], 1)
        ends = [float(a[rows].min()), float(a[rows].max())]
        data.append(
            {
                "type": "scatter",
                "mode": "lines",
                "name": "straight-line fit",
                "x": ends,
                "y": [float(slope * end + intercept) for end in ends],
            }
        )
    title = f"{y} against {x}"
    if len(shown) < len(rows):
        title += f" ({len(shown):,} of {len(rows):,} rows drawn)"
    return _chart("scatter", title, data, x, y)


def plot_heatmap(frame: pd.DataFrame, columns: list[str] | None = None) -> dict:
    result = correlation_matrix(frame, columns)
    names = [text(name) for name in result["columns"]]
    data = [
        {
            "type": "heatmap",
            "x": names,
            "y": names,
            "z": result["matrix"],
            "zmin": -1,
            "zmax": 1,
            "texttemplate": "%{z:.2f}",
            "hovertemplate": "%{y} and %{x}: %{z:.3f}<extra></extra>",
        }
    ]
    chart = _chart("heatmap", f"{result['method'].title()} correlation", data)
    chart["figure"]["layout"]["yaxis"] = {"autorange": "reversed"}
    return chart


def plot_bar(frame: pd.DataFrame, x: str, y: str | None = None, agg: str = "sum") -> dict:
    """One bar for each value of `x`: how many rows it has, or an aggregate of `y`."""
    if x not in frame.columns or column_type(frame[x]) not in ("categorical", "boolean"):
        raise ValueError(f"'{x}' is not a categorical or yes/no column.")
    present = frame[frame[x].notna()]
    keys = np.array([str(value) for value in present[x]], dtype=object)
    values = None if y is None else numbers(numeric_column(present, y))
    reduce = {"sum": np.nansum, "mean": np.nanmean, "count": len}["count" if y is None else agg]
    totals = [
        (name, float(reduce(keys[keys == name] if y is None else values[keys == name])))
        for name in sorted(set(keys))
    ]
    totals.sort(key=lambda item: (-item[1], item[0]))
    # One row for each group is already its figure (an average, say): nothing is added up.
    alone = y is not None and len(set(keys)) == len(keys)
    label = "Count" if y is None else y if alone else f"{agg} of {y}"
    data = [
        {
            "type": "bar",
            "x": [text(name) for name, _ in totals[:MAX_GROUPS]],
            "y": [total for _, total in totals[:MAX_GROUPS]],
            "hovertemplate": "%{x}<br>%{y:,}<extra></extra>",
        }
    ]
    title = f"{label} by {x}" + (f" (top {MAX_GROUPS})" if len(totals) > MAX_GROUPS else "")
    chart = _chart("bar", title, data, x, label)
    chart["figure"]["layout"]["xaxis"]["type"] = "category"
    return chart


def date_labels(dates: pd.Series) -> list[str]:
    """Dates as text: the day, or the time as well when any value has one."""
    timed = bool((dates.dt.normalize() != dates).any())
    return list(dates.dt.strftime("%Y-%m-%d %H:%M:%S" if timed else "%Y-%m-%d"))


def plot_line(frame: pd.DataFrame, x: str, y: str, by: str | None = None) -> dict:
    """One line: the numbers of `y` in the order of the dates in `x`; with `by`, one line for each
    value of that column."""
    ordered = frame[[x, y] + ([by] if by else [])].dropna().sort_values(x, kind="stable")
    groups = (
        [(None, ordered)]
        if by is None
        else [
            (name, ordered[ordered[by].astype(str) == name])
            for name in sorted(set(ordered[by].astype(str)))
        ]
    )
    data = [
        {
            "type": "scatter",
            "mode": "lines",
            **({} if name is None else {"name": text(name)}),
            "x": date_labels(part[x]),
            "y": [float(value) for value in part[y]],
            "hovertemplate": "%{x}<br>%{y:,}<extra></extra>",
        }
        for name, part in groups
    ]
    chart = _chart("line", f"{y} over {x}" + (f" by {by}" if by else ""), data, x, y)
    if by:
        chart["figure"]["layout"]["legend"] = {"title": {"text": text(by)}}
    return chart


def plot_contingency(frame: pd.DataFrame, a: str, b: str) -> dict:
    """Observed counts of two categorical columns, one cell for each pair of values."""
    rows = frame[[a, b]].dropna().astype(str)
    table = pd.crosstab(rows[a], rows[b])
    data = [
        {
            "type": "heatmap",
            "x": [text(x) for x in table.columns],
            "y": [text(y) for y in table.index],
            "z": table.to_numpy().tolist(),
            "texttemplate": "%{z}",
            "hovertemplate": "%{y} and %{x}: %{z} rows<extra></extra>",
        }
    ]
    chart = _chart("contingency", f"Counts of {a} by {b}", data, b, a)
    chart["figure"]["layout"]["yaxis"]["autorange"] = "reversed"
    return chart
