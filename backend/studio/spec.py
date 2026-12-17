"""The dashboard spec (Studio plan, Week 1): the dataset, the measures and dimensions, the filters,
and the tiles with their layout. A spec is plain data; nothing in it is code.

`parse` returns a Spec or raises SpecError whose `reasons` are sentences a person can act on.
"""

import re
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

SPEC_VERSION = 3  # 3: linked tables (Week 15); 2: pages and hierarchies (Week 13). Older specs are migrated when read
ColumnType = Literal["numeric", "categorical", "datetime", "boolean"]
Grain = Literal["year", "quarter", "month"]
Sort = Literal["value_desc", "value_asc", "label_asc", "label_desc"]
BASE_OPS = ("sum", "average", "count", "distinct_count", "min", "max")
ADDITIVE = ("sum", "count")  # the groups of a breakdown add up to the whole
# Calculations (Week 10): measures worked out from another measure (`of`).
COMPARES = ("yoy", "mom", "previous_period")  # need a complete previous period
TIME_OPS = ("growth", *COMPARES, "ytd")  # use the main date; by group they follow the date groups
CUMULATIVE = ("ytd", "running_total", "percent_of_total")  # add up groups, so sum or count only
DERIVED = (*TIME_OPS, "running_total", "percent_of_total", "rank")
VALUE_OPS = ("previous_period", "ytd", "running_total")  # shown like the measure they come from
GRID_COLUMNS = 12
# Studio v2, Week 11: the intermediate charts. Their rules and data shaping are in backend/studio/charts/.
CHART_KINDS = (
    "stacked_bar",
    "stacked_bar_100",
    "area",
    "stacked_area",
    "combo",
    "pie",
    "donut",
    "histogram",
    "matrix",
    "heatmap",
    "scatter",
    # Studio v2, Week 12: the advanced charts
    "waterfall",
    "funnel",
    "treemap",
    "small_multiples",
    "gauge",
    "box_plot",
    "bullet",
    "sankey",
)
# Charts Power BI has no visual for: the Power BI export leaves them out and says so (spec.Tile.studio_only).
STUDIO_ONLY_KINDS = ("box_plot", "bullet", "sankey")
# Tiles a click can select on: the value clicked on the category axis (or the slice) filters the others.
SELECTABLE_KINDS = (
    "bar",
    "line",
    "stacked_bar",
    "stacked_bar_100",
    "area",
    "stacked_area",
    "combo",
    "pie",
    "donut",
)
NEVER_RISES = (
    "sum",
    "count",
    "distinct_count",
)  # with rows that are never negative, a filter cannot raise it


class _Part(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a misspelt setting is an error, not ignored


class Column(_Part):
    name: str
    type: ColumnType


class DatasetRef(_Part):
    dataset_id: str
    version: str  # which state of the data the dashboard was built on
    columns: list[Column]  # the schema at that version, for the compatibility check


class TableRef(_Part):
    """A lookup table linked to the main dataset (Studio v2, Week 15). Its columns are used in the spec as
    `alias.column`, for example `customers.segment`."""

    alias: str  # lower-case letters, digits and underscores; the name the model and the queries give it
    dataset_id: str
    version: str  # the version of the lookup dataset the link was checked on
    columns: list[Column]  # its schema at that version, for the compatibility check


class Relationship(_Part):
    """Many main rows to one lookup row: `main_column` of the main dataset names `column` of the table `table`.
    Accepted by the user (and checked for duplicate keys) before it is copied here."""

    main_column: str
    table: str  # a TableRef alias
    column: str


class Format(_Part):
    kind: Literal["number", "currency", "percent", "integer", "decimals", "units"] = "number"
    currency: str | None = None  # a three-letter code, for kind "currency"
    places: int | None = Field(None, ge=0, le=6)
    unit: str | None = None  # for kind "units"


class Measure(_Part):
    id: str
    op: Literal[
        "sum",
        "average",
        "count",
        "distinct_count",
        "min",
        "max",
        "ratio",
        "growth",
        "yoy",
        "mom",
        "previous_period",
        "ytd",
        "percent_of_total",
        "running_total",
        "rank",
    ]
    field: str | None = None  # a count with no field counts rows
    numerator: str | None = None  # ratio: two other measures, each worked out over the same rows
    denominator: str | None = None
    of: str | None = None  # growth and the other calculations: the measure they are worked out from
    total: Literal["all_rows", "ignore_dimension"] | None = None  # percent_of_total: what 100% is
    ties: Literal["skip", "dense"] | None = None  # rank: 1,1,3 (skip) or 1,1,2 (dense)
    format: Format = Format()


class Dimension(_Part):
    id: str
    field: str
    grain: Grain | None = None  # set on a date column: group by year, quarter or month
    sort: Sort | None = None  # default: value_desc for categories, label_asc for dates
    top: int | None = Field(None, ge=1)  # keep only the first N groups after sorting


class Filter(_Part):
    id: str
    field: str
    kind: Literal["category", "date"]
    # Tiles the filter applies to. Left out: a category filter applies to every tile, and a date
    # filter to the tiles whose date field is the filter's own field.
    applies_to: list[str] | None = None


Colour = Literal["green", "amber", "red", "blue", "grey", "white"]
# Studio v2, Week 13: a page is a screen of tiles. A "detail" page is what "Open details" opens: it is
# filtered to the value clicked on a tile whose dimension is the page's `field`. A "tooltip" page is a small
# set of tiles shown when the pointer rests on such a value.
PAGE_KINDS = ("page", "detail", "tooltip")
TOOLTIP_KINDS = (
    "kpi",
    "bar",
    "line",
)  # a tooltip is small: these kinds, and at most TOOLTIP_TILES of them
TOOLTIP_TILES = 4


class FormatRule(_Part):
    """Conditional formatting on a table column or a matrix: colour by threshold, a colour scale, or data bars."""

    kind: Literal["threshold", "scale", "bars"]
    measure: str | None = None  # the table column (a measure id); a matrix has one measure, so none
    op: Literal[">", ">=", "<", "<=", "between"] | None = None  # threshold
    value: float | None = None  # threshold: the number compared with; between: the lower end
    upper: float | None = None  # between: the upper end (both ends count)
    color: Colour | None = (
        None  # threshold: the cell colour; bars: the bar colour (blue if left out)
    )
    low: Colour | None = None  # scale: the colour of the lowest value
    high: Colour | None = None  # scale: the colour of the highest value


class Period(_Part):
    """A waterfall's period: whole days, both ends counting. The label is shown on the chart."""

    label: str = ""
    start: str
    end: str


class Tile(_Part):
    id: str
    kind: Literal[
        "kpi",
        "bar",
        "line",
        "table",
        "stacked_bar",
        "stacked_bar_100",
        "area",
        "stacked_area",
        "combo",
        "pie",
        "donut",
        "histogram",
        "matrix",
        "heatmap",
        "scatter",
        "waterfall",
        "funnel",
        "treemap",
        "small_multiples",
        "gauge",
        "box_plot",
        "bullet",
        "sankey",
    ]
    measure: str | None = None  # kpi, bar, line and the one-measure charts
    measures: list[str] = []  # table: one column each; combo: bars then line; scatter: x then y
    dimension: str | None = None
    date: str | None = None  # the date column this tile is about; date filters bind to it
    title: str = ""
    series: str | None = None  # a dimension id: the stacks, or the columns of a matrix or heatmap
    field: str | None = None  # histogram: the number column that is binned
    rules: list[FormatRule] = []  # table and matrix: conditional formatting
    page: str | None = None  # the page the tile is on; left out: the first page
    tooltip: str | None = (
        None  # a tooltip page shown when the pointer rests on a value of this tile
    )
    periods: list[Period] = []  # waterfall: the two periods compared
    stages: list[str] = []  # funnel: the values of the dimension that are the stages, in order
    target: float | None = (
        None  # gauge, bullet: a fixed target (else the second measure is the target)
    )
    studio_only: bool = False  # set for box plot, bullet and Sankey: not in the Power BI export

    @model_validator(mode="after")
    def _flag_studio_only(self):
        if self.kind in STUDIO_ONLY_KINDS:
            self.studio_only = True
        return self

    @property
    def measure_ids(self) -> list[str]:
        return self.measures or ([self.measure] if self.measure else [])


class Place(_Part):
    tile: str
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    w: int = Field(ge=1)
    h: int = Field(ge=1)


class Page(_Part):
    id: str
    title: str = ""
    kind: Literal["page", "detail", "tooltip"] = "page"
    field: str | None = (
        None  # detail and tooltip pages: the column whose value the page is filtered to
    )
    filters: list[Filter] = (
        []
    )  # page-level filters: they apply to this page's tiles and to no others


class Hierarchy(_Part):
    """A declared hierarchy: the columns from the broadest level to the finest, such as category then
    sub-category. Every value of a level must belong to exactly one value of the level above; the data
    is checked when the hierarchy is saved (backend/studio/hierarchies.py)."""

    id: str
    levels: list[str]


def _first_page() -> list[Page]:
    return [Page(id="page1", title="Page 1")]


class Spec(_Part):
    spec_version: int = SPEC_VERSION
    dataset: DatasetRef
    main_date: str | None = None  # the date column that time comparisons and the grain use
    timezone: str = "UTC"  # dates in the data are UTC; they are grouped and filtered in this zone
    measures: list[Measure] = []
    dimensions: list[Dimension] = []
    filters: list[Filter] = []
    tiles: list[Tile] = []
    layout: list[Place] = []
    pages: list[Page] = Field(default_factory=_first_page)
    hierarchies: list[Hierarchy] = []
    tables: list[TableRef] = []  # linked lookup tables (spec version 3)
    relationships: list[Relationship] = (
        []
    )  # one per table: how its rows are found from the main table


ALIAS = re.compile(r"[a-z][a-z0-9_]{0,39}")


def lookup_field(spec: "Spec", field: str) -> tuple[TableRef, str] | None:
    """(table, column) when `field` is `alias.column` of a linked table and not a column of the main
    dataset; None otherwise (a main column wins over a table's name)."""
    if "." not in field or any(c.name == field for c in spec.dataset.columns):
        return None
    alias, _, name = field.partition(".")
    table = next((t for t in spec.tables if t.alias == alias), None)
    if table is None or not any(c.name == name for c in table.columns):
        return None
    return table, name


def field_kinds(spec: "Spec") -> dict[str, str]:
    """The kind of every field a dimension, filter or page may use: the main columns by name and the
    linked tables' columns as `alias.column`."""
    kinds = {c.name: c.type for c in spec.dataset.columns}
    for table in spec.tables:
        for c in table.columns:
            kinds.setdefault(f"{table.alias}.{c.name}", c.type)
    return kinds


def used_lookup_fields(spec: "Spec") -> list[str]:
    """The `alias.column` fields a dimension, filter or page of the spec uses, in spec order, once each."""
    from backend.studio import pages  # it reads this module, so it is loaded late

    fields = [d.field for d in spec.dimensions] + [f.field for f in pages.all_filters(spec)]
    fields += [p.field for p in spec.pages if p.field]
    return list(dict.fromkeys(f for f in fields if lookup_field(spec, f)))


def used_tables(spec: "Spec") -> list[TableRef]:
    """The linked tables a dimension, filter or page of the spec uses, in spec order: only these are
    joined into a query and written into the Power BI model."""
    found = {lookup_field(spec, f)[0].alias for f in used_lookup_fields(spec)}
    return [t for t in spec.tables if t.alias in found]


def relationship_of(spec: "Spec", table: TableRef) -> Relationship:
    return next(r for r in spec.relationships if r.table == table.alias)


def tile_date(spec: "Spec", tile: Tile) -> str | None:
    """The date column a tile is about: its own setting, else the date it groups by, else the main date."""
    if tile.date:
        return tile.date
    dimension = next((d for d in spec.dimensions if d.id == tile.dimension), None)
    if dimension and dimension.grain:
        return dimension.field
    return spec.main_date


class SpecError(ValueError):
    def __init__(self, reasons: list[str]):
        super().__init__(" ".join(reasons))
        self.reasons = reasons


def _where(location: tuple) -> str:
    return ".".join(f"[{part + 1}]" if isinstance(part, int) else str(part) for part in location)


def _plain(error: dict) -> str:
    where = _where(error["loc"])
    kind = error["type"]
    if kind == "missing":
        return f"'{where}' is required."
    if kind == "extra_forbidden":
        return f"'{where}' is not a setting Studio knows."
    if kind == "literal_error":
        return f"'{where}' must be one of {error['ctx']['expected']}."
    return f"'{where}': {error['msg']}."


def _duplicates(kind: str, ids: list[str]) -> list[str]:
    return [f"Two {kind} are called '{i}'." for i in sorted({i for i in ids if ids.count(i) > 1})]


def _measure_problems(m: Measure, kinds: dict, measures: dict, spec: Spec) -> list[str]:
    found = []
    if m.op in ("sum", "average", "min", "max", "distinct_count") and m.field is None:
        return [f"Measure '{m.id}' works on a column but names none."]
    if m.field is not None and m.field not in kinds:
        if lookup_field(spec, m.field):
            return [
                f"Measure '{m.id}' uses '{m.field}', a column of a linked table; measures can use "
                "the columns of the main dataset only."
            ]
        return [f"Measure '{m.id}' uses the column '{m.field}', which the dataset does not have."]
    if m.op in ("sum", "average", "min", "max") and kinds[m.field] != "numeric":
        verb = {
            "sum": "adds up",
            "average": "averages",
            "min": "takes the smallest of",
            "max": "takes the largest of",
        }[m.op]
        found.append(f"Measure '{m.id}' {verb} '{m.field}', which is not a number column.")
    if m.op == "ratio":
        for role, ref in (("numerator", m.numerator), ("denominator", m.denominator)):
            if ref is None:
                found.append(f"Measure '{m.id}' is a ratio but names no {role}.")
            elif ref not in measures:
                found.append(
                    f"Measure '{m.id}' uses the measure '{ref}' as its {role}, which is not defined."
                )
            elif measures[ref].op not in BASE_OPS:
                found.append(
                    f"Measure '{m.id}' divides by or into '{ref}', which is not a plain measure; a ratio of a ratio or a growth is not supported."
                )
    if m.op == "growth":
        if m.of is None or m.of not in measures:
            found.append(f"Measure '{m.id}' is a growth but names no defined measure to compare.")
        elif measures[m.of].op == "growth":
            found.append(f"Measure '{m.id}' is the growth of a growth, which is not supported.")
        elif measures[m.of].op in DERIVED:
            found.append(
                f"Measure '{m.id}' is worked out from '{m.of}', which is not a plain measure; "
                "a calculation of a calculation is not supported."
            )
        if spec.main_date is None:
            found.append(
                f"Measure '{m.id}' compares with the previous period, so the spec needs a main date."
            )
    if m.op in DERIVED and m.op != "growth":
        found += _calculation_problems(m, measures, spec)
    f = m.format
    if f.kind == "currency" and not (f.currency and len(f.currency) == 3 and f.currency.isalpha()):
        found.append(f"Measure '{m.id}' is a currency but gives no three-letter code such as USD.")
    if f.kind == "units" and not f.unit:
        found.append(f"Measure '{m.id}' is in units but names no unit.")
    return found


def _calculation_problems(m: Measure, measures: dict, spec: Spec) -> list[str]:
    """What is wrong with a comparison, year to date, share, running total or rank measure, apart
    from the tiles that show it."""
    if m.of is None or m.of not in measures:
        return [
            f"Measure '{m.id}' is worked out from another measure but names none that is defined."
        ]
    base = measures[m.of]
    found = []
    if base.op in DERIVED:
        found.append(
            f"Measure '{m.id}' is worked out from '{m.of}', which is not a plain measure; "
            "a calculation of a calculation is not supported."
        )
    elif m.op in CUMULATIVE and base.op not in ADDITIVE:
        found.append(
            f"Measure '{m.id}' adds up groups, so it needs a sum or a count, not '{m.of}' "
            f"({base.op.replace('_', ' ')}): the groups of that do not add up."
        )
    if m.op in TIME_OPS and spec.main_date is None:
        found.append(f"Measure '{m.id}' compares periods, so the spec needs a main date.")
    if m.op == "percent_of_total" and m.total is None:
        found.append(
            f"Measure '{m.id}' is a share but does not say what the total is: use 'all_rows' "
            "(every row that passes the filters) or 'ignore_dimension' (the filters on the "
            "tile's own dimension are ignored)."
        )
    if m.op == "rank" and m.ties is None:
        found.append(
            f"Measure '{m.id}' is a rank but does not say how ties are ranked: "
            "'skip' (1, 1, 3) or 'dense' (1, 1, 2)."
        )
    return found


def _shows_growth(spec: Spec, dimension_id: str, measures: dict) -> bool:
    return any(
        measures[i].op in TIME_OPS
        for tile in spec.tiles
        if tile.dimension == dimension_id
        for i in tile.measure_ids
        if i in measures
    )


def _tile_problems(t: Tile, measures: dict, dimensions: dict, spec: Spec) -> list[str]:
    from backend.studio import charts  # the charts package reads this module, so it is loaded late

    if t.kind in CHART_KINDS:
        return charts.problems(spec, t, measures, dimensions)
    found = charts.plain_problems(t)
    ids = t.measure_ids
    if t.kind == "table":
        if not ids:
            found.append(f"Tile '{t.id}' is a table, so it needs at least one measure.")
    elif t.measures:
        found.append(f"Tile '{t.id}' is not a table, so it takes one measure, not a list.")
    elif not t.measure:
        found.append(f"Tile '{t.id}' needs a measure.")
    for i in ids:
        if i not in measures:
            found.append(f"Tile '{t.id}' uses the measure '{i}', which is not defined.")
    if t.dimension is not None and t.dimension not in dimensions:
        found.append(f"Tile '{t.id}' uses the dimension '{t.dimension}', which is not defined.")
    dimension = dimensions.get(t.dimension)
    if t.kind in ("bar", "table") and t.dimension is None:
        found.append(f"Tile '{t.id}' is a {t.kind}, so it needs a dimension.")
    if t.kind == "kpi" and t.dimension is not None:
        found.append(f"Tile '{t.id}' is a number, so it cannot have a dimension.")
    if t.kind == "line":
        if dimension is None:
            found.append(f"Tile '{t.id}' is a line, so it needs a date dimension.")
        elif dimension.grain is None:
            found.append(
                f"Tile '{t.id}' is a line, but dimension '{dimension.id}' is not grouped by year, quarter or month."
            )
    for i in ids:
        if i in measures and measures[i].op in TIME_OPS and t.kind != "kpi":
            shows = (
                "growth" if measures[i].op == "growth" else "a comparison with an earlier period"
            )
            if dimension is None or dimension.grain is None or dimension.field != spec.main_date:
                found.append(
                    f"Tile '{t.id}' shows {shows}, so its dimension must group the main date by year, quarter or month."
                )
            elif dimension.top is not None:
                found.append(
                    f"Tile '{t.id}' shows {shows}, which needs every period, so the dimension cannot keep only the top {dimension.top}."
                )
        if i in measures and measures[i].op in ("running_total", "percent_of_total", "rank"):
            found += _group_calculation_problems(t, measures[i], dimension, spec)
    return found


def _group_calculation_problems(
    t: Tile, m: Measure, dimension: Dimension | None, spec: Spec
) -> list[str]:
    """A share, running total or rank is about groups; a running total or rank also needs an order."""
    if t.kind == "kpi":
        what = {"percent_of_total": "a share of a total", "running_total": "a running total"}.get(
            m.op, "a rank"
        )
        return [
            f"Tile '{t.id}' is a number, but '{m.id}' is {what}, which needs groups: "
            "use a bar, line or table with a dimension."
        ]
    if dimension is None:
        return []  # reported already: the tile needs a dimension
    sort = dimension.sort or ("label_asc" if dimension.grain else "value_desc")
    # The groups are ordered (and a top N is cut) by the value of the tile's first measure.
    first = next((x for x in spec.measures if x.id == t.measure_ids[0]), None)
    order_of = first.of if first is not None and first.op in DERIVED else t.measure_ids[0]
    if m.op == "running_total":
        if dimension.grain:
            if dimension.field != spec.main_date:
                return [
                    f"Tile '{t.id}' keeps a running total, which follows the main date; "
                    f"its dimension groups '{dimension.field}'."
                ]
            if sort.startswith("value"):
                return [
                    f"Tile '{t.id}' keeps a running total, which follows the dates, "
                    "so the dimension cannot be sorted by value."
                ]
            if dimension.top is not None and sort == "label_desc":
                return [
                    f"Tile '{t.id}' keeps a running total but only the last {dimension.top} "
                    "periods, so it would start part way through. Sort the dates oldest first, "
                    "or keep every period."
                ]
        elif not sort.startswith("value"):
            return [
                f"Tile '{t.id}' keeps a running total over '{dimension.field}', which must be "
                "ranked by value (highest or lowest first) so that the order means something."
            ]
        elif order_of != m.of:
            return [
                f"Tile '{t.id}' keeps a running total of '{m.of}' in the order of '{order_of}' "
                "(its first column). Put a measure of the same values first, so that the order "
                "follows them."
            ]
    if m.op == "rank" and dimension.top is not None and sort != "value_desc":
        return [
            f"Tile '{t.id}' ranks groups but keeps only the first {dimension.top} in the order "
            f"'{sort}', so the ranks would be among those only. Sort by value, highest first, "
            "to rank the top."
        ]
    if m.op == "rank" and dimension.top is not None and order_of != m.of:
        return [
            f"Tile '{t.id}' ranks '{m.of}' but keeps the top {dimension.top} by '{order_of}' "
            "(its first column), so the ranks would be among those only. Put a measure of the "
            "same values first, or keep every group."
        ]
    return []


def problems(spec: Spec) -> list[str]:
    """Everything wrong with how the parts refer to one another and to the data."""
    found = []
    if spec.spec_version != SPEC_VERSION:
        found.append(
            f"This dashboard was saved as spec version {spec.spec_version}; "
            f"this Studio reads version {SPEC_VERSION}."
        )
    kinds = {c.name: c.type for c in spec.dataset.columns}
    shown = field_kinds(spec)  # dimensions, filters and pages may also use a linked table's columns
    measures = {m.id: m for m in spec.measures}
    tiles = {t.id for t in spec.tiles}
    found += _duplicates("measures", [m.id for m in spec.measures])
    found += _duplicates("dimensions", [d.id for d in spec.dimensions])
    every_filter = [*spec.filters, *(f for page in spec.pages for f in page.filters)]
    found += _duplicates("filters", [f.id for f in every_filter])
    found += _duplicates("tiles", [t.id for t in spec.tiles])

    try:
        ZoneInfo(spec.timezone)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        found.append(f"'{spec.timezone}' is not a time zone name such as 'Asia/Kolkata' or 'UTC'.")
    if spec.main_date is not None and kinds.get(spec.main_date) != "datetime":
        found.append(f"The main date '{spec.main_date}' is not a date column of the dataset.")
    for m in spec.measures:
        found += _measure_problems(m, kinds, measures, spec)
    found += _link_problems(spec)
    for d in spec.dimensions:
        if d.field not in shown:
            found.append(
                f"Dimension '{d.id}' uses the column '{d.field}', which the dataset does not have."
            )
        elif d.grain and shown[d.field] != "datetime":
            found.append(
                f"Dimension '{d.id}' groups by {d.grain}, but '{d.field}' is not a date column."
            )
        elif d.sort and d.sort.startswith("value") and _shows_growth(spec, d.id, measures):
            found.append(
                f"Dimension '{d.id}' is sorted by value, but growth can only follow the dates."
            )
    for f in every_filter:
        if f.field not in shown:
            found.append(
                f"Filter '{f.id}' uses the column '{f.field}', which the dataset does not have."
            )
        elif f.kind == "date" and shown[f.field] != "datetime":
            found.append(f"Filter '{f.id}' is a date range, but '{f.field}' is not a date column.")
        elif f.kind == "category" and shown[f.field] not in ("categorical", "boolean"):
            found.append(
                f"Filter '{f.id}' lists categories, but '{f.field}' is not a category column."
            )
        for tile_id in f.applies_to or []:
            if tile_id not in tiles:
                found.append(f"Filter '{f.id}' is bound to a tile '{tile_id}' that does not exist.")
    for t in spec.tiles:
        found += _tile_problems(t, measures, {d.id: d for d in spec.dimensions}, spec)
    for t in spec.tiles:
        if t.date and kinds.get(t.date) != "datetime":
            found.append(f"Tile '{t.id}' is about the date '{t.date}', which is not a date column.")
    from backend.studio import pages  # it reads this module, so it is loaded late

    return found + pages.problems(spec) + _layout_problems(spec, tiles)


def _link_problems(spec: Spec) -> list[str]:
    """What is wrong with the linked tables, their relationships, and the fields that use them. A linked
    table's column may be used as a category (a dimension, a category filter, a detail page) only.
    """
    found = _duplicates("tables", [t.alias for t in spec.tables])
    main = {c.name: c.type for c in spec.dataset.columns}
    aliases = {t.alias: t for t in spec.tables}
    for t in spec.tables:
        if not ALIAS.fullmatch(t.alias) or t.alias == "data":
            found.append(
                f"'{t.alias}' is not a table name Studio can use: lower-case letters, digits and "
                "underscores, starting with a letter, and not 'data'."
            )
        if t.dataset_id == spec.dataset.dataset_id:
            found.append(
                f"The table '{t.alias}' is the main dataset; a dataset is not linked to itself."
            )
    for t in spec.tables:
        links = [r for r in spec.relationships if r.table == t.alias]
        if len(links) != 1:
            found.append(
                f"The table '{t.alias}' needs exactly one relationship, and has {len(links)}."
            )
    for r in spec.relationships:
        table = aliases.get(r.table)
        if table is None:
            found.append(f"A relationship names the table '{r.table}', which is not linked.")
            continue
        there = {c.name: c.type for c in table.columns}
        if r.main_column not in main:
            found.append(
                f"The link to '{r.table}' uses '{r.main_column}', which the main dataset does not have."
            )
        elif r.column not in there:
            found.append(
                f"The link to '{r.table}' uses '{r.column}', which that table does not have."
            )
        elif main[r.main_column] != there[r.column] or main[r.main_column] not in (
            "categorical",
            "numeric",
        ):
            found.append(
                f"The link '{r.main_column}' to '{r.table}.{r.column}' joins columns of different kinds, "
                "or a kind that cannot be a key."
            )
    for t in used_tables(
        spec
    ):  # joined, its columns sit beside the main ones: a name may not be on both
        clash = sorted({f"{t.alias}.{c.name}" for c in t.columns} & main.keys())
        if clash:
            found.append(
                f"The main dataset has a column called '{clash[0]}', which is also a field of the linked table "
                f"'{t.alias}'; link that table under another name."
            )
    from backend.studio import pages  # it reads this module, so it is loaded late

    shown = field_kinds(spec)
    users = [("Dimension", d.id, d.field) for d in spec.dimensions]
    users += [("Filter", f.id, f.field) for f in pages.all_filters(spec)]
    users += [("Page", p.id, p.field) for p in spec.pages if p.field]
    for what, name, field in users:
        if lookup_field(spec, field) and shown.get(field) != "categorical":
            found.append(
                f"{what} '{name}' uses '{field}', a column of a linked table that is not a text category; "
                "only text columns of a linked table can group or filter."
            )
    return found


def _layout_problems(spec: Spec, tiles: set[str]) -> list[str]:
    found = []
    for place in spec.layout:
        if place.tile not in tiles:
            found.append(f"The layout places a tile '{place.tile}' that does not exist.")
        elif place.x + place.w > GRID_COLUMNS:
            found.append(
                f"The layout puts tile '{place.tile}' past the right edge of the {GRID_COLUMNS}-column grid."
            )
    first = spec.pages[0].id if spec.pages else ""
    on = {t.id: t.page or first for t in spec.tiles}  # tiles on different pages cannot overlap
    for n, a in enumerate(spec.layout):
        for b in spec.layout[n + 1 :]:
            if on.get(a.tile) != on.get(b.tile):
                continue
            if a.x < b.x + b.w and b.x < a.x + a.w and a.y < b.y + b.h and b.y < a.y + a.h:
                found.append(f"Tiles '{a.tile}' and '{b.tile}' overlap in the layout.")
    return found


def parse(raw: dict) -> Spec:
    if isinstance(raw, dict) and raw.get("spec_version", SPEC_VERSION) < SPEC_VERSION:
        from backend.studio import migrations  # it reads this module, so it is loaded late

        try:
            raw = migrations.migrate(raw)
        except migrations.MigrationError as error:
            raise SpecError([str(error)]) from None
    try:
        spec = Spec.model_validate(raw)
    except ValidationError as error:
        raise SpecError([_plain(e) for e in error.errors()]) from None
    if found := problems(spec):
        raise SpecError(found)
    return spec
