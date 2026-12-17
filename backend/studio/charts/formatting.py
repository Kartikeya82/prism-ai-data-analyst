"""Conditional formatting of tables and matrices: colour by threshold, a colour scale, data bars.

The colours are named (a few, so that text stays readable on them) and worked out here, in the
backend, so that the screen, the HTML export and a test all read the same style for a cell:

    {"background": "#c8e6c9"}              a threshold or scale colour
    {"bar": 0.43, "bar_color": "#90caf9"}  a data bar, as a fraction of the width of the cell

Threshold rules are tried in the order given and the first that matches colours the cell; a scale colours
every cell; a data bar goes beside the background. A cell with no number has no style. A scale runs from
the lowest to the highest value of its column (the whole grid for a matrix) over the cells shown.
"""

from backend.studio.spec import FormatRule, Tile

COLORS = {
    "green": "#c8e6c9",
    "amber": "#ffe0b2",
    "red": "#ffcdd2",
    "blue": "#bbdefb",
    "grey": "#e0e0e0",
    "white": "#ffffff",
}
BAR_DEFAULT = "blue"
OPS = {
    ">": lambda v, a, b: v > a,
    ">=": lambda v, a, b: v >= a,
    "<": lambda v, a, b: v < a,
    "<=": lambda v, a, b: v <= a,
    "between": lambda v, a, b: a <= v <= b,
}


def problems(tile: Tile, measures: dict) -> list[str]:
    """Rules on a tile that cannot have them, or rules that cannot work."""
    if not tile.rules:
        return []
    if tile.kind not in ("table", "matrix"):
        return [f"Tile '{tile.id}' has formatting rules, which only a table or a matrix can have."]
    found = []
    for n, rule in enumerate(tile.rules, start=1):
        where = f"Rule {n} of tile '{tile.id}'"
        if tile.kind == "table":
            if rule.measure is None:
                found.append(f"{where} must name the table column (a measure) it formats.")
            elif rule.measure not in tile.measure_ids:
                found.append(
                    f"{where} formats '{rule.measure}', which is not a column of the table."
                )
        elif rule.measure not in (None, tile.measure):
            found.append(
                f"{where} formats '{rule.measure}', but the matrix shows '{tile.measure}'."
            )
        if rule.kind == "threshold":
            if rule.op is None or rule.value is None or rule.color is None:
                found.append(f"{where} is a threshold, so it needs op, value and color.")
            elif rule.op == "between" and (rule.upper is None or rule.upper < rule.value):
                found.append(
                    f"{where} is 'between' two numbers, so it needs an upper end that is not below the lower."
                )
            elif rule.op != "between" and rule.upper is not None:
                found.append(f"{where} gives an upper end, which only 'between' uses.")
        elif rule.kind == "scale":
            if rule.low is None or rule.high is None:
                found.append(f"{where} is a colour scale, so it needs a low and a high color.")
            elif rule.low == rule.high:
                found.append(f"{where} is a colour scale with the same color at both ends.")
        elif any(x is not None for x in (rule.op, rule.value, rule.upper, rule.low, rule.high)):
            found.append(f"{where} is a data bar, which has only a color.")
    return found


def _mix(a: str, b: str, t: float) -> str:
    pa = [int(COLORS[a][i : i + 2], 16) for i in (1, 3, 5)]
    pb = [int(COLORS[b][i : i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(pa, pb))


def style_column(rules: list[FormatRule], values: list[float | None]) -> list[dict | None]:
    """The style of each value of one column (or of a whole matrix) under the rules that apply to it."""
    known = [v for v in values if isinstance(v, (int, float))]
    low, high = (min(known), max(known)) if known else (0, 0)
    out: list[dict | None] = []
    for v in values:
        style: dict = {}
        if isinstance(v, (int, float)):
            for rule in rules:
                if rule.kind == "threshold" and "background" not in style:
                    if OPS[rule.op](v, rule.value, rule.upper):
                        style["background"] = COLORS[rule.color]
                elif rule.kind == "scale" and "background" not in style:
                    t = (v - low) / (high - low) if high > low else 0.5
                    style["background"] = _mix(rule.low, rule.high, t)
                elif rule.kind == "bars" and "bar" not in style:
                    left, right = min(0, low), max(0, high)
                    style["bar"] = (v - left) / (right - left) if right > left else 0.0
                    style["bar_color"] = COLORS[rule.color or BAR_DEFAULT]
        out.append(style or None)
    return out


def apply(tile: Tile, shown: dict) -> None:
    """Add `styles` to a finished table or matrix result: one entry per cell, in the shape of its cells."""
    if not tile.rules or shown.get("status") == "failed":
        return
    if tile.kind == "table" and shown.get("rows") is not None:
        rows = shown["rows"]
        styles = [[None] for _ in rows]
        for n, measure in enumerate(tile.measure_ids, start=1):
            mine = [r for r in tile.rules if r.measure == measure]
            column = style_column(mine, [r[n] for r in rows]) if mine else [None] * len(rows)
            for line, style in zip(styles, column):
                line.append(style)
        shown["styles"] = styles
    elif tile.kind == "matrix" and shown.get("cells") is not None:
        cells = shown["cells"]
        flat = style_column(list(tile.rules), [v for line in cells for v in line])
        width = len(cells[0]) if cells else 0
        shown["styles"] = [flat[i * width : (i + 1) * width] for i in range(len(cells))]
