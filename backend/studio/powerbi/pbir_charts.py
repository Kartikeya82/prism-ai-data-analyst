"""The Power BI side of the Week 11 charts: which of them can be exported, which fields go to which role of
the visual, and conditional formatting.

Not exportable, and why (listed in the export's refusal, never written wrongly):
  histogram  Power BI has no visual that bins a column by Studio's rule (a column chart of a hand-made bin
             column would be a different chart).
  heatmap    Power BI has no heatmap visual; a matrix with a colour scale is a different visual.
Also blocked: a colour scale and threshold rules on the same column (Power BI keeps one background
format per column), and a series that groups a date other than the main date (one Date table).

The conditional formatting objects are not covered by Microsoft's published schema (it leaves the
properties of an object open), so the schema check cannot catch a wrong one; they have to be opened in
Power BI Desktop. See docs/studio-week11.md.
"""

from backend.studio.spec import FormatRule, Spec, Tile

NOT_EXPORTABLE = {
    "histogram": "Power BI has no visual that bins a column by Studio's rule.",
    "heatmap": "Power BI has no heatmap visual.",
}
COMPARISON = {">": 1, ">=": 2, "<": 3, "<=": 4}  # the schema's ComparisonKind
ROLES = {  # Studio tile kind -> the roles of the visual, in the order the fields are given
    "stacked_bar": ("Category", "Series", "Y"),
    "stacked_bar_100": ("Category", "Series", "Y"),
    "stacked_area": ("Category", "Series", "Y"),
    "area": ("Category", "Y"),
    "combo": ("Category", "Y", "Y2"),  # Y: the columns, Y2: the line
    "pie": ("Category", "Y"),
    "donut": ("Category", "Y"),
    "scatter": ("Category", "X", "Y"),
    "matrix": ("Rows", "Columns", "Values"),
}


def blocked(spec: Spec) -> list[str]:
    """Reasons the new charts of this dashboard cannot be exported (one sentence each)."""
    reasons = []
    dims = {d.id: d for d in spec.dimensions}
    for tile in spec.tiles:
        title = tile.title or tile.id
        if tile.kind in NOT_EXPORTABLE:
            reasons.append(f"'{title}' is a {tile.kind}: {NOT_EXPORTABLE[tile.kind]}")
        series = dims.get(tile.series)
        if series is not None and series.grain and series.field != spec.main_date:
            reasons.append(
                f"'{title}' splits by the date '{series.field}'; the export has one Date table, "
                f"for the main date{f' ({spec.main_date})' if spec.main_date else ''}."
            )
        for measure in {r.measure for r in tile.rules}:
            mine = [r for r in tile.rules if r.measure == measure]
            if any(r.kind == "scale" for r in mine) and any(r.kind == "threshold" for r in mine):
                reasons.append(
                    f"'{title}' colours one column by a scale and by thresholds; Power BI keeps one "
                    "background format for a column."
                )
            if sum(r.kind == "scale" for r in mine) > 1:
                reasons.append(f"'{title}' has two colour scales on one column.")
    return reasons


def order(tile: Tile, category: dict, series: dict | None, measures: list[dict]) -> list[dict]:
    """The fields in the order of the roles of the tile's visual."""
    if series is not None:  # stacks and matrix: groups, series, the one measure
        return [category, series, measures[0]]
    return [category, *measures]  # area, pie, donut, combo (two), scatter (x, y)


# --- conditional formatting -------------------------------------------------------------------------------------


def _text(value: str) -> dict:
    return {"Literal": {"Value": "'" + value + "'"}}


def _colour(hex_: str) -> dict:
    return {"solid": {"color": {"expr": _text(hex_)}}}


def _number(value: float) -> dict:
    return {"Literal": {"Value": f"{float(value)!r}D"}}


def _compare(kind: int, field: dict, value: float) -> dict:
    return {"Comparison": {"ComparisonKind": kind, "Left": field, "Right": _number(value)}}


def _condition(rule: FormatRule, field: dict) -> dict:
    if rule.op == "between":
        return {
            "And": {
                "Left": _compare(2, field, rule.value),
                "Right": _compare(4, field, rule.upper),
            }
        }
    return _compare(COMPARISON[rule.op], field, rule.value)


def objects(
    tile: Tile, field_for: dict[str, dict], reference: dict[str, str], colors: dict
) -> dict:
    """The `objects` of a table or matrix visual for the tile's rules.

    field_for: measure id -> its field expression; reference: measure id -> the query reference (Entity.Property)
    that selects its column; colors: the palette (name -> hex). Empty when the tile has no rules.
    """
    values, bars = [], []
    for measure in dict.fromkeys(r.measure or tile.measure for r in tile.rules):
        mine = [r for r in tile.rules if (r.measure or tile.measure) == measure]
        field = field_for[measure]
        selector = {"metadata": reference[measure]}
        thresholds = [r for r in mine if r.kind == "threshold"]
        scale = next((r for r in mine if r.kind == "scale"), None)
        if thresholds:
            cases = [
                {"Condition": _condition(r, field), "Value": _text(colors[r.color])}
                for r in thresholds
            ]
            colour = _colour_expression({"Conditional": {"Cases": cases}})
        elif scale:
            fill = {
                "linearGradient2": {
                    "min": {"color": _text(colors[scale.low])},
                    "max": {"color": _text(colors[scale.high])},
                    "nullColoringStrategy": {"strategy": _text("noColor")},
                }
            }
            colour = _colour_expression({"FillRule": {"Input": field, "FillRule": fill}})
        else:
            colour = None
        if colour:
            values.append({"properties": {"backColor": colour}, "selector": selector})
        for bar in (r for r in mine if r.kind == "bars"):
            hex_ = colors[bar.color or "blue"]
            bars.append(
                {
                    "properties": {
                        "dataBars": {
                            "positiveColor": _colour(hex_),
                            "negativeColor": _colour(hex_),
                            "axisColor": _colour("#808080"),
                            "reverseDirection": {"expr": {"Literal": {"Value": "false"}}},
                            "hideText": {"expr": {"Literal": {"Value": "false"}}},
                        }
                    },
                    "selector": selector,
                }
            )
    out = {}
    if values:
        out["values"] = values
    if bars:
        out["columnFormatting"] = bars
    return out


def _colour_expression(expression: dict) -> dict:
    return {"solid": {"color": {"expr": expression}}}
