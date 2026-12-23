"""The Power BI side of the Week 11 charts: which of them can be exported, which fields go to which role of
the visual, and conditional formatting.

Not exportable, and why (listed in the export's refusal, never written wrongly):
  heatmap    Power BI has no heatmap visual; a matrix with a colour scale is a different visual.
A histogram is exported as a column chart of a count by two calculated columns (the bin's label and its lower
edge) whose bins are cut once, at export time, by Studio's own rule from the exported rows; see
docs/studio-powerbi-comparisons.md for how that differs from Studio under a filter.
Also blocked: a colour scale and threshold rules on the same column (Power BI keeps one background
format per column), and a series that groups a date other than the main date (one Date table).

The conditional formatting objects are not covered by Microsoft's published schema (it leaves the
properties of an object open), so the schema check cannot catch a wrong one; they have to be opened in
Power BI Desktop. See docs/studio-week11.md.
"""

from backend.studio.spec import STUDIO_ONLY_KINDS, FormatRule, Spec, Tile

NOT_EXPORTABLE = {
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


# Week 12 (not opened in Power BI Desktop; see docs/studio-week12.md). The role names are Power BI's own for
# these visuals as far as is known; Microsoft's published schema leaves the names of roles open, so the
# schema check cannot tell a wrong one.
ADVANCED_ROLES = {
    "waterfall": ("Category", "Y"),  # the change measure of the tile, by the breakdown
    "funnel": ("Category", "Y"),
    "treemap": ("Group", "Values"),
    "gauge": ("Y", "TargetValue"),
}
ADVANCED = (*ADVANCED_ROLES, "small_multiples")
# The role of the small-multiples well in a line or column chart: "Rows" in the capabilities of Power BI
# Desktop 2.161.851.0's own cartesian visuals (read from its bundled scripts, and an export opened in
# Desktop; see tests/studio/powerbi_results.md). None would block the export with a reason.
SMALL_MULTIPLES_ROLE: str | None = "Rows"


def change_measure(tile: Tile) -> str:
    """The name of the model measure that holds a waterfall's change between its two periods."""
    return f"{tile.id} (waterfall change)"


def bin_label_column(field: str) -> str:
    """The calculated column of the data table that holds a histogram's bin as Studio words it."""
    return f"{field} (bin)"


def bin_start_column(field: str) -> str:
    """The calculated column that holds the bin's lower edge (the label column is sorted by it)."""
    return f"{field} (bin start)"


def count_measure(tile: Tile) -> str:
    """The name of the model measure that counts a histogram's values (rows with no value are in no bin)."""
    return f"{tile.id} (histogram count)"


def target_measure(tile: Tile) -> str:
    """The name of the model measure that holds a gauge's fixed target."""
    return f"{tile.id} (gauge target)"


def skipped(spec: Spec) -> list[str]:
    """What the export leaves out because Power BI has no visual for it (one sentence each)."""
    return [
        f"'{t.title or t.id}' is a {t.kind.replace('_', ' ')}, which only Studio draws; it is not in "
        "the Power BI report."
        for t in spec.tiles
        if t.kind in STUDIO_ONLY_KINDS
    ]


def without_studio_only(spec: Spec) -> Spec:
    """The dashboard as the export sees it: the Studio-only tiles and their places are gone."""
    gone = {t.id for t in spec.tiles if t.studio_only}
    if not gone:
        return spec
    return spec.model_copy(
        update={
            "tiles": [t for t in spec.tiles if t.id not in gone],
            "layout": [p for p in spec.layout if p.tile not in gone],
            "filters": [
                (
                    f.model_copy(update={"applies_to": [i for i in f.applies_to if i not in gone]})
                    if f.applies_to
                    else f
                )
                for f in spec.filters
            ],
        }
    )


def blocked(spec: Spec) -> list[str]:
    """Reasons the new charts of this dashboard cannot be exported (one sentence each)."""
    reasons = []
    dims = {d.id: d for d in spec.dimensions}
    for tile in spec.tiles:
        title = tile.title or tile.id
        if tile.kind in NOT_EXPORTABLE:
            reasons.append(f"'{title}' is a {tile.kind}: {NOT_EXPORTABLE[tile.kind]}")
        if tile.kind == "waterfall" and (tile.date or spec.main_date) != spec.main_date:
            reasons.append(
                f"'{title}' compares periods of '{tile.date}'; the export has one Date table, "
                f"for the main date{f' ({spec.main_date})' if spec.main_date else ''}."
            )
        if tile.kind == "funnel" and "Unknown" in tile.stages:
            reasons.append(
                f"'{title}' has the stage 'Unknown', which stands for missing values in Studio; a "
                "Power BI filter on that text would not find them."
            )
        if tile.kind == "small_multiples" and SMALL_MULTIPLES_ROLE is None:
            reasons.append(
                f"'{title}' is small multiples; the export cannot write the visual's small-multiples "
                "well until its name has been confirmed in Power BI Desktop."
            )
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
        if colour:  # per cell: without the wildcard Desktop draws no colour (checked in Desktop)
            each = {"data": [{"dataViewWildcard": {"matchingOption": 1}}], **selector}
            values.append({"properties": {"backColor": colour}, "selector": each})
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
