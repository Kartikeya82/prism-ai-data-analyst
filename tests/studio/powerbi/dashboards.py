"""The five dashboards the Power BI check exports (Week 9), each with the states it is compared in.
Specs are built from the data so that the date ranges, regions and products exist."""

import pandas as pd

from tests.studio.helpers import kpi

CLEAN, HARD = "clean", "hard"
ALL_MEASURES = [
    {"id": "total", "op": "sum", "field": "amount"},
    {"id": "mean", "op": "average", "field": "amount"},
    {"id": "rows", "op": "count"},
    {"id": "priced", "op": "count", "field": "amount"},
    {"id": "products", "op": "distinct_count", "field": "product"},
    {"id": "least", "op": "min", "field": "amount"},
    {"id": "most", "op": "max", "field": "amount"},
    {"id": "units", "op": "sum", "field": "quantity"},
    {"id": "per_unit", "op": "ratio", "numerator": "total", "denominator": "units"},
    {"id": "change", "op": "growth", "of": "total"},
]
FILTERS = [
    {"id": "when", "field": "order_date", "kind": "date"},
    {"id": "region", "field": "region", "kind": "category"},
]
# The hard data's region column has spellings that differ only by capitals (Power BI cannot tell them
# apart), so the hard-data dashboards filter and group by other columns; the block is tested separately.
HARD_FILTERS = [
    {"id": "when", "field": "order_date", "kind": "date"},
    {"id": "status", "field": "status", "kind": "category"},
]


def _layout(tiles: list) -> list:
    return [
        {"tile": t["id"], "x": (i % 3) * 4, "y": (i // 3) * 3, "w": 4, "h": 3}
        for i, t in enumerate(tiles)
    ]


def _range(frame: pd.DataFrame, offset: int, days: int) -> dict:
    first = frame["order_date"].dropna().min().normalize()
    start = first + pd.Timedelta(days=offset)
    return {"start": str(start.date()), "end": str((start + pd.Timedelta(days=days - 1)).date())}


def _regions(frame: pd.DataFrame, n: int) -> list[str]:
    return sorted(frame["region"].dropna().value_counts().index[:n])


def every_measure(frame: pd.DataFrame):
    tiles = [
        *[kpi(f"k_{m['id']}", m["id"]) for m in ALL_MEASURES],
        {
            "id": "by_region",
            "kind": "bar",
            "measure": "total",
            "dimension": "region",
            "title": "Revenue by region",
        },
        {
            "id": "by_month",
            "kind": "line",
            "measure": "total",
            "dimension": "month",
            "title": "Revenue by month",
        },
        {
            "id": "grid",
            "kind": "table",
            "measures": ["total", "rows", "products"],
            "dimension": "region",
            "title": "Grid",
        },
    ]
    dims = [
        {"id": "region", "field": "region"},
        {"id": "month", "field": "order_date", "grain": "month"},
    ]
    regions = _regions(frame, 2)
    window = _range(frame, 60, 60)
    states = {
        "base": {},
        "filtered": {"filters": {"region": regions, "when": window}},
        "date range only": {"filters": {"when": window}},
        "selection": {"selections": {"by_region": [regions[0]]}},
    }
    return "Every measure", CLEAN, ALL_MEASURES, dims, FILTERS, tiles, states


def missing_values(frame: pd.DataFrame):
    measures = [
        {"id": "rows", "op": "count"},
        {"id": "priced", "op": "count", "field": "amount"},
        {"id": "mean", "op": "average", "field": "amount"},
        {"id": "least", "op": "min", "field": "amount"},
        {"id": "most", "op": "max", "field": "amount"},
        {"id": "statuses", "op": "distinct_count", "field": "status"},
        {"id": "total", "op": "sum", "field": "amount"},
        {"id": "units", "op": "sum", "field": "quantity"},
        {"id": "per_unit", "op": "ratio", "numerator": "total", "denominator": "units"},
    ]
    tiles = [
        *[kpi(f"k_{m['id']}", m["id"]) for m in measures],
        {
            "id": "by_currency",
            "kind": "bar",
            "measure": "mean",
            "dimension": "currency",
            "title": "Average by currency",
        },
        {
            "id": "by_status",
            "kind": "bar",
            "measure": "rows",
            "dimension": "status",
            "title": "Rows by status",
        },
        {
            "id": "by_month",
            "kind": "line",
            "measure": "priced",
            "dimension": "month",
            "title": "Priced rows by month",
        },
        {
            "id": "grid",
            "kind": "table",
            "measures": ["mean", "least", "most", "statuses"],
            "dimension": "status",
            "title": "Grid",
        },
    ]
    dims = [
        {"id": "currency", "field": "currency"},
        {"id": "status", "field": "status"},
        {"id": "month", "field": "order_date", "grain": "month"},
    ]
    states = {
        "base": {},
        "unknown status": {"filters": {"status": ["Unknown"]}},
        "completed or unknown, in a window": {
            "filters": {"status": ["completed", "Unknown"], "when": _range(frame, 30, 90)}
        },
        "selection": {"selections": {"by_status": ["Unknown"]}},
    }
    return "Missing values", HARD, measures, dims, HARD_FILTERS, tiles, states


def two_currencies(frame: pd.DataFrame):
    measures = [
        {
            "id": "usd",
            "op": "sum",
            "field": "amount",
            "format": {"kind": "currency", "currency": "USD"},
        },
        {
            "id": "eur",
            "op": "sum",
            "field": "amount",
            "format": {"kind": "currency", "currency": "EUR", "places": 0},
        },
        {
            "id": "avg",
            "op": "average",
            "field": "amount",
            "format": {"kind": "decimals", "places": 3},
        },
        {"id": "orders", "op": "count", "format": {"kind": "integer"}},
        {
            "id": "units",
            "op": "sum",
            "field": "quantity",
            "format": {"kind": "units", "unit": "pcs"},
        },
        {
            "id": "share",
            "op": "ratio",
            "numerator": "usd",
            "denominator": "units",
            "format": {"kind": "currency", "currency": "GBP", "places": 1},
        },
        {"id": "growth", "op": "growth", "of": "usd"},
    ]
    tiles = [
        *[kpi(f"k_{m['id']}", m["id"]) for m in measures],
        {
            "id": "by_currency",
            "kind": "bar",
            "measure": "usd",
            "dimension": "currency",
            "title": "Amount by currency",
        },
        {
            "id": "orders_by_currency",
            "kind": "bar",
            "measure": "orders",
            "dimension": "currency",
            "title": "Orders by currency",
        },
    ]
    dims = [{"id": "currency", "field": "currency"}]
    filters = [*HARD_FILTERS, {"id": "currency", "field": "currency", "kind": "category"}]
    states = {
        "base": {},
        "EUR only": {"filters": {"currency": ["EUR"]}},
        "USD in a window": {"filters": {"currency": ["USD"], "when": _range(frame, 90, 60)}},
        "selection": {"selections": {"by_currency": ["EUR"]}},
    }
    return "Two currencies", HARD, measures, dims, filters, tiles, states


def refunds(frame: pd.DataFrame):
    measures = [
        {"id": "total", "op": "sum", "field": "amount"},
        {"id": "least", "op": "min", "field": "amount"},
        {"id": "most", "op": "max", "field": "amount"},
        {"id": "mean", "op": "average", "field": "amount"},
        {"id": "rows", "op": "count"},
        {"id": "change", "op": "growth", "of": "total"},
    ]
    tiles = [
        *[kpi(f"k_{m['id']}", m["id"]) for m in measures],
        {
            "id": "worst",
            "kind": "bar",
            "measure": "total",
            "dimension": "worst_products",
            "title": "Lowest ten products",
        },
        {
            "id": "by_status",
            "kind": "bar",
            "measure": "least",
            "dimension": "status",
            "title": "Largest refund by status",
        },
        {
            "id": "by_month",
            "kind": "line",
            "measure": "total",
            "dimension": "month",
            "title": "Revenue by month",
        },
    ]
    dims = [
        {"id": "worst_products", "field": "product", "top": 10, "sort": "value_asc"},
        {"id": "status", "field": "status"},
        {"id": "month", "field": "order_date", "grain": "month"},
    ]
    states = {
        "base": {},
        "window": {"filters": {"when": _range(frame, 120, 90)}},
        "completed only": {"filters": {"status": ["completed"]}},
        "selection": {
            "selections": {"by_status": [str(frame["status"].dropna().value_counts().index[0])]}
        },
    }
    return "Refunds", HARD, measures, dims, HARD_FILTERS, tiles, states


def top_n_and_sorting(frame: pd.DataFrame):
    measures = [
        {"id": "total", "op": "sum", "field": "amount"},
        {"id": "rows", "op": "count"},
    ]
    tiles = [
        kpi("k_total", "total"),
        {
            "id": "top5",
            "kind": "bar",
            "measure": "total",
            "dimension": "top5",
            "title": "Top 5 products",
        },
        {
            "id": "bottom8",
            "kind": "bar",
            "measure": "total",
            "dimension": "bottom8",
            "title": "Bottom 8 products",
        },
        {
            "id": "by_region",
            "kind": "bar",
            "measure": "rows",
            "dimension": "region_az",
            "title": "Rows by region, A to Z",
        },
        {
            "id": "by_status",
            "kind": "bar",
            "measure": "rows",
            "dimension": "status_za",
            "title": "Rows by status, Z to A",
        },
        {
            "id": "months",
            "kind": "line",
            "measure": "total",
            "dimension": "month",
            "title": "By month",
        },
        {
            "id": "quarters",
            "kind": "line",
            "measure": "total",
            "dimension": "quarter",
            "title": "By quarter",
        },
        {"id": "years", "kind": "line", "measure": "rows", "dimension": "year", "title": "By year"},
        {
            "id": "grid",
            "kind": "table",
            "measures": ["total", "rows"],
            "dimension": "top5",
            "title": "Table",
        },
    ]
    dims = [
        {"id": "top5", "field": "product", "top": 5},
        {"id": "bottom8", "field": "product", "top": 8, "sort": "value_asc"},
        {"id": "region_az", "field": "region", "sort": "label_asc"},
        {"id": "status_za", "field": "status", "sort": "label_desc"},
        {"id": "month", "field": "order_date", "grain": "month"},
        {"id": "quarter", "field": "order_date", "grain": "quarter"},
        {"id": "year", "field": "order_date", "grain": "year"},
    ]
    top = str(frame.groupby("product")["amount"].sum().sort_values().index[-1])
    states = {
        "base": {},
        "window": {"filters": {"when": _range(frame, 150, 120)}},
        "selection": {"selections": {"top5": [top]}},
        "region": {"filters": {"region": _regions(frame, 1)}},
    }
    return "Top N and sorting", HARD, measures, dims, FILTERS, tiles, states


# --- Weeks 10-12 (added by the review of those weeks) ---------------------------------------------------------


def _t(tile_id: str, kind: str, title: str, **parts) -> dict:
    return {"id": tile_id, "kind": kind, "title": title, **parts}


def calculations(frame: pd.DataFrame):
    """Week 10: every calculation the export writes. Comparisons and year to date as single numbers (by
    group they block the export), shares, a running total by date and ranks by a category."""
    measures = [
        {"id": "total", "op": "sum", "field": "amount"},
        {"id": "rows", "op": "count"},
        {"id": "mean", "op": "average", "field": "amount"},
        {"id": "yoy", "op": "yoy", "of": "total"},
        {"id": "mom", "op": "mom", "of": "total"},
        {"id": "before", "op": "previous_period", "of": "total"},
        {"id": "ytd", "op": "ytd", "of": "total"},
        {"id": "yoy_rows", "op": "yoy", "of": "rows"},
        {"id": "mom_mean", "op": "mom", "of": "mean"},
        {"id": "share", "op": "percent_of_total", "of": "total", "total": "all_rows"},
        {"id": "share_ig", "op": "percent_of_total", "of": "rows", "total": "ignore_dimension"},
        {"id": "cum", "op": "running_total", "of": "total"},
        {"id": "rank", "op": "rank", "of": "total", "ties": "skip"},
        {"id": "rank_dense", "op": "rank", "of": "mean", "ties": "dense"},
    ]
    tiles = [
        *[kpi(f"k_{m}", m) for m in ("yoy", "mom", "before", "ytd", "yoy_rows", "mom_mean")],
        _t("share", "bar", "Share of revenue by region", measure="share", dimension="region"),
        _t("share_ig", "bar", "Share of rows, all regions", measure="share_ig", dimension="region"),
        _t("cum", "line", "Running total by month", measure="cum", dimension="month"),
        _t("ranks", "table", "Ranks", measures=["total", "rank"], dimension="product"),
        _t(
            "ranks_dense",
            "table",
            "Dense ranks",
            measures=["mean", "rank_dense"],
            dimension="status",
        ),
    ]
    dims = [
        {"id": "region", "field": "region"},
        {"id": "month", "field": "order_date", "grain": "month"},
        {"id": "product", "field": "product"},
        {"id": "status", "field": "status"},
    ]
    regions = _regions(frame, 2)
    q1 = {"start": "2026-01-01", "end": "2026-03-31"}
    states = {
        "base": {},
        "first quarter of 2026": {"filters": {"when": q1}},
        "February 2026": {"filters": {"when": {"start": "2026-02-01", "end": "2026-02-28"}}},
        "a mid-month window": {"filters": {"when": _range(frame, 400, 45)}},
        "regions and a window": {"filters": {"when": q1, "region": regions}},
        "selection": {"selections": {"share": [regions[0]]}, "filters": {"when": q1}},
    }
    return "Calculations (Week 10)", CLEAN, measures, dims, FILTERS, tiles, states


def intermediate_charts(frame: pd.DataFrame):
    """Week 11: every exportable chart, and conditional formatting on a table and a matrix."""
    measures = [
        {"id": "total", "op": "sum", "field": "amount"},
        {"id": "rows", "op": "count"},
        {"id": "mean", "op": "average", "field": "amount"},
        {"id": "units", "op": "sum", "field": "quantity"},
    ]
    tiles = [
        _t("table", "table", "Formatted table", measures=["total", "rows", "mean"], dimension="region",
           rules=[{"kind": "scale", "measure": "total", "low": "white", "high": "green"},
                  {"kind": "bars", "measure": "rows", "color": "blue"},
                  {"kind": "threshold", "measure": "mean", "op": "between", "value": 60, "upper": 70, "color": "amber"}]),
        _t("matrix", "matrix", "Average by region and status", measure="mean", dimension="region", series="status",
           rules=[{"kind": "threshold", "op": ">=", "value": 65, "color": "green"},
                  {"kind": "threshold", "op": "<", "value": 60, "color": "red"}]),
        _t("stack", "stacked_bar", "Revenue by region and status", measure="total", dimension="region", series="status"),
        _t("stack100", "stacked_bar_100", "Rows by status and region", measure="rows", dimension="status", series="region"),
        _t("area", "area", "Average by quarter", measure="mean", dimension="quarter"),
        _t("sarea", "stacked_area", "Revenue by month and region", measure="total", dimension="month", series="region"),
        _t("combo", "combo", "Revenue and average by region", measures=["total", "mean"], dimension="region"),
        _t("pie", "pie", "Rows by status", measure="rows", dimension="status"),
        _t("donut", "donut", "Units by region", measure="units", dimension="region"),
        _t("scatter", "scatter", "Revenue against units, by product", measures=["total", "units"], dimension="product"),
    ]  # fmt: skip
    dims = [
        {"id": "region", "field": "region"},
        {"id": "status", "field": "status"},
        {"id": "product", "field": "product"},
        {"id": "month", "field": "order_date", "grain": "month"},
        {"id": "quarter", "field": "order_date", "grain": "quarter"},
    ]
    regions = _regions(frame, 2)
    states = {
        "base": {},
        "window": {"filters": {"when": _range(frame, 90, 120)}},
        "regions": {"filters": {"region": regions}},
        "selection": {"selections": {"stack": [regions[0]]}},
    }
    return "Intermediate charts (Week 11)", CLEAN, measures, dims, FILTERS, tiles, states


def advanced_charts(frame: pd.DataFrame):
    """Week 12: waterfall, funnel, treemap (40 products: 30 named and 'Other'), gauges, small multiples."""
    measures = [
        {"id": "total", "op": "sum", "field": "amount"},
        {"id": "rows", "op": "count"},
        {"id": "mean", "op": "average", "field": "amount"},
        {"id": "units", "op": "sum", "field": "quantity"},
    ]
    halves = [
        {"label": "First half 2025", "start": "2025-01-01", "end": "2025-06-30"},
        {"label": "Second half 2025", "start": "2025-07-01", "end": "2025-12-31"},
    ]
    tiles = [
        _t("waterfall", "waterfall", "Change by region", measure="total", dimension="region", periods=halves),
        _t("funnel", "funnel", "Rows by status", measure="rows", dimension="status", stages=["completed", "cancelled"]),
        _t("treemap", "treemap", "Revenue by product", measure="total", dimension="product"),
        _t("gauge", "gauge", "Revenue against a target", measure="total", target=1500000),
        _t("gauge2", "gauge", "Revenue against units", measures=["total", "units"]),
        _t("multiples", "small_multiples", "Revenue by month, per region", measure="total", dimension="month", series="region"),
        _t("multiples2", "small_multiples", "Average by status, per region", measure="mean", dimension="status", series="region"),
    ]  # fmt: skip
    dims = [
        {"id": "region", "field": "region"},
        {"id": "status", "field": "status"},
        {"id": "product", "field": "product"},
        {"id": "month", "field": "order_date", "grain": "month"},
    ]
    regions = _regions(frame, 2)
    states = {
        "base": {},
        "window": {"filters": {"when": {"start": "2025-04-01", "end": "2025-09-30"}}},
        "regions": {"filters": {"region": regions}},
    }
    return "Advanced charts (Week 12)", CLEAN, measures, dims, FILTERS, tiles, states


def charts_on_hard_data(frame: pd.DataFrame):
    """Weeks 10-12 on the hard data: missing values, refunds, two currencies (no region: its spellings differ
    only by capitals, which blocks the export)."""
    measures = [
        {"id": "total", "op": "sum", "field": "amount"},
        {"id": "rows", "op": "count"},
        {"id": "mean", "op": "average", "field": "amount"},
        {"id": "least", "op": "min", "field": "amount"},
        {"id": "yoy", "op": "yoy", "of": "total"},
        {"id": "ytd", "op": "ytd", "of": "rows"},
        {"id": "share", "op": "percent_of_total", "of": "total", "total": "all_rows"},
        {"id": "share_ig", "op": "percent_of_total", "of": "rows", "total": "ignore_dimension"},
        {"id": "cum", "op": "running_total", "of": "rows"},
        {"id": "rank", "op": "rank", "of": "least", "ties": "skip"},
    ]
    tiles = [
        kpi("k_yoy", "yoy"),
        kpi("k_ytd", "ytd"),
        _t("share", "bar", "Share by status", measure="share", dimension="status"),
        _t("share_ig", "bar", "Share of rows by currency", measure="share_ig", dimension="currency"),
        _t("cum", "line", "Running rows by month", measure="cum", dimension="month"),
        _t("rank", "table", "Rank of the largest refund", measures=["least", "rank"], dimension="status"),
        _t("stack", "stacked_bar", "Revenue by status and currency", measure="total", dimension="status", series="currency"),
        _t("combo", "combo", "Revenue and largest refund", measures=["total", "least"], dimension="status"),
        _t("matrix", "matrix", "Average by currency and status", measure="mean", dimension="currency", series="status",
           rules=[{"kind": "scale", "low": "red", "high": "green"}]),
        _t("pie", "pie", "Rows by currency", measure="rows", dimension="currency"),
        _t("waterfall", "waterfall", "Change by status", measure="total", dimension="status",
           periods=[{"start": "2025-01-01", "end": "2025-06-30"}, {"start": "2025-07-01", "end": "2025-12-31"}]),
        _t("treemap", "treemap", "Rows by status", measure="rows", dimension="status"),
        _t("gauge", "gauge", "Revenue against a target", measure="total", target=2000000),
        _t("scatter", "scatter", "Revenue against rows, by status", measures=["total", "rows"], dimension="status"),
    ]  # fmt: skip
    dims = [
        {"id": "status", "field": "status"},
        {"id": "currency", "field": "currency"},
        {"id": "month", "field": "order_date", "grain": "month"},
    ]
    filters = [*HARD_FILTERS, {"id": "currency", "field": "currency", "kind": "category"}]
    states = {
        "base": {},
        "window": {"filters": {"when": {"start": "2026-01-01", "end": "2026-03-31"}}},
        "EUR, unknown status": {
            "filters": {"currency": ["EUR"], "status": ["Unknown", "completed"]}
        },
        "selection": {
            "selections": {"pie": ["EUR"]},
            "filters": {"when": {"start": "2026-01-01", "end": "2026-03-31"}},
        },
    }
    return "Weeks 10-12 on the hard data", HARD, measures, dims, filters, tiles, states


def _drill(tile: str, values: list, from_page: str, page: str, **more) -> dict:
    return {"page": page, "drill": {"tile": tile, "values": values, "from_page": from_page}, **more}


def pages_and_drill_through(frame: pd.DataFrame):
    """Week 13 (added by its review): pages, a page filter, a drill-through detail page and a tooltip page.
    A detail page's state is Studio's drill (the value and everything that restricted the clicked tile);
    a tooltip state is what POST /tooltip runs."""
    measures = [
        {"id": "total", "op": "sum", "field": "amount"},
        {"id": "rows", "op": "count"},
        {"id": "share", "op": "percent_of_total", "of": "total", "total": "all_rows"},
        {"id": "rank", "op": "rank", "of": "total", "ties": "skip"},
    ]
    tiles = [
        kpi("k_total", "total"),
        _t("by_region", "bar", "Revenue by region", measure="total", dimension="region", tooltip="tip"),
        _t("by_status", "bar", "Rows by status", measure="rows", dimension="status"),
        _t("s_total", "kpi", "Revenue (second page)", measure="total", page="second"),
        _t("s_region", "bar", "Revenue by region (second page)", measure="total", dimension="region", page="second"),
        _t("d_total", "kpi", "Revenue of the region", measure="total", page="details"),
        _t("d_rows", "kpi", "Rows of the region", measure="rows", page="details"),
        _t("d_share", "bar", "Share by status", measure="share", dimension="status", page="details"),
        _t("d_rank", "table", "Rank of statuses", measures=["total", "rank"], dimension="status", page="details"),
        _t("d_combo", "combo", "Revenue and rows by status", measures=["total", "rows"], dimension="status", page="details"),
        _t("d_month", "line", "Revenue by month", measure="total", dimension="month", page="details"),
        _t("t_total", "kpi", "Revenue", measure="total", page="tip"),
        _t("t_rows", "kpi", "Rows", measure="rows", page="tip"),
    ]  # fmt: skip
    dims = [
        {"id": "region", "field": "region"},
        {"id": "status", "field": "status"},
        {"id": "month", "field": "order_date", "grain": "month"},
    ]
    statuses = sorted(frame["status"].dropna().unique())
    pages = [
        {"id": "overview", "title": "Overview"},
        {
            "id": "second",
            "title": "Second",
            "filters": [{"id": "p_status", "field": "status", "kind": "category"}],
        },
        {"id": "details", "title": "Region details", "kind": "detail", "field": "region"},
        {"id": "tip", "title": "Region tooltip", "kind": "tooltip", "field": "region"},
    ]
    regions = _regions(frame, 3)
    window = _range(frame, 60, 120)
    states = {
        "base": {},
        "page filter set, first page": {"filters": {"p_status": [statuses[0]]}},
        "second page, page filter and window": {
            "page": "second",
            "filters": {"p_status": [statuses[0]], "when": window},
        },
        "details of a region": _drill("by_region", [regions[0]], "overview", "details"),
        "details under filters and a selection": _drill(
            "by_region",
            [regions[1]],
            "overview",
            "details",
            filters={"when": window, "region": regions[:2]},
            selections={"by_status": [statuses[0]]},
        ),
        "details from the second page": _drill(
            "s_region",
            [regions[2]],
            "second",
            "details",
            filters={"p_status": statuses[:2]},
        ),
        "tooltip of a region": _drill("by_region", [regions[0]], "overview", "tip"),
        "tooltip under a window": _drill(
            "by_region", [regions[1]], "overview", "tip", filters={"when": window}
        ),
    }
    return (
        "Pages, drill-through and tooltips (Week 13)",
        CLEAN,
        measures,
        dims,
        FILTERS,
        tiles,
        states,
        pages,
    )


def pages_on_hard_data(frame: pd.DataFrame):
    """Week 13 on the hard data: a detail page on status (with Unknown, the missing status), a tooltip page on
    currency, the undated rows (a month line on the detail page) and a waterfall on the detail page.
    """
    measures = [
        {"id": "total", "op": "sum", "field": "amount"},
        {"id": "rows", "op": "count"},
        {"id": "mean", "op": "average", "field": "amount"},
    ]
    tiles = [
        kpi("k_rows", "rows"),
        _t("by_status", "bar", "Rows by status", measure="rows", dimension="status"),
        _t("by_currency", "bar", "Revenue by currency", measure="total", dimension="currency", tooltip="tip"),
        _t("d_rows", "kpi", "Rows of the status", measure="rows", page="details"),
        _t("d_mean", "kpi", "Average of the status", measure="mean", page="details"),
        _t("d_month", "line", "Rows by month", measure="rows", dimension="month", page="details"),
        _t("d_waterfall", "waterfall", "Change by currency", measure="total", dimension="currency", page="details",
           periods=[{"start": "2025-01-01", "end": "2025-06-30"}, {"start": "2025-07-01", "end": "2025-12-31"}]),
        _t("t_total", "kpi", "Revenue", measure="total", page="tip"),
        _t("t_status", "bar", "Rows by status", measure="rows", dimension="status", page="tip"),
    ]  # fmt: skip
    dims = [
        {"id": "status", "field": "status"},
        {"id": "currency", "field": "currency"},
        {"id": "month", "field": "order_date", "grain": "month"},
    ]
    pages = [
        {"id": "overview", "title": "Overview"},
        {"id": "details", "title": "Status details", "kind": "detail", "field": "status"},
        {"id": "tip", "title": "Currency tooltip", "kind": "tooltip", "field": "currency"},
    ]
    window = {"start": "2026-01-01", "end": "2026-03-31"}
    states = {
        "base": {},
        "details of the missing status": _drill("by_status", ["Unknown"], "overview", "details"),
        "details of completed": _drill("by_status", ["completed"], "overview", "details"),
        "details of two statuses, a window and a currency": _drill(
            "by_status",
            ["completed", "Unknown"],
            "overview",
            "details",
            filters={"when": window},
            selections={"by_currency": ["EUR"]},
        ),
        "tooltip of EUR": _drill("by_currency", ["EUR"], "overview", "tip"),
        "tooltip of EUR, unknown status": _drill(
            "by_currency", ["EUR"], "overview", "tip", filters={"status": ["Unknown"]}
        ),
    }
    return (
        "Pages on the hard data (Week 13)",
        HARD,
        measures,
        dims,
        HARD_FILTERS,
        tiles,
        states,
        pages,
    )


# --- Weeks 14-15 (added by their review): linked tables ----------------------------------------------------
# The linked benchmark (benchmarks/studio_linked): sales with customers_unique and products linked many-to-one.
# Orphan keys and sales with no customer show as Unknown. LINKED_ODD adds keys Power BI may read differently
# (a lookup row with no key, an empty-text key, a key with a trailing space); the main date is sale_date.
LINKED, LINKED_ODD = "linked", "linked_odd"
LINKED_MEASURES = [
    {"id": "revenue", "op": "sum", "field": "amount"},
    {"id": "orders", "op": "count"},
    {"id": "buyers", "op": "distinct_count", "field": "customer_id"},
    {"id": "mean", "op": "average", "field": "amount"},
]
LINKED_DIMS = [
    {"id": "segment", "field": "customers_unique.segment"},
    {"id": "category", "field": "products.category"},
    {"id": "country", "field": "customers_unique.country"},
    {"id": "month", "field": "sale_date", "grain": "month"},
]
LINKED_FILTERS = [
    {"id": "when", "field": "sale_date", "kind": "date"},
    {"id": "f_segment", "field": "customers_unique.segment", "kind": "category"},
    {"id": "f_category", "field": "products.category", "kind": "category"},
]
WINDOW = {"start": "2025-03-01", "end": "2025-06-30"}


def linked_tables(frame: pd.DataFrame):
    """Lookup dimensions and filters (with Unknown), measures of the main table grouped by a lookup field."""
    tiles = [
        kpi("k_revenue", "revenue"),
        kpi("k_orders", "orders"),
        kpi("k_buyers", "buyers"),
        _t("by_segment", "bar", "Revenue by segment", measure="revenue", dimension="segment"),
        _t("by_category", "bar", "Orders by category", measure="orders", dimension="category"),
        _t("grid", "table", "By country", measures=["revenue", "orders", "buyers", "mean"], dimension="country"),
        _t("by_month", "line", "Revenue by month", measure="revenue", dimension="month"),
        _t("stack", "stacked_bar", "Segment by category", measure="revenue", dimension="segment", series="category"),
        _t("pie", "pie", "Revenue by category", measure="revenue", dimension="category"),
    ]  # fmt: skip
    states = {
        "base": {},
        "segment Consumer": {"filters": {"f_segment": ["Consumer"]}},
        "segment Unknown": {"filters": {"f_segment": ["Unknown"]}},
        "category Books and Unknown": {"filters": {"f_category": ["Books", "Unknown"]}},
        "click Unknown on the segment bar": {"selections": {"by_segment": ["Unknown"]}},
        "window and Corporate": {"filters": {"when": WINDOW, "f_segment": ["Corporate"]}},
        "click Books, Small Business filter": {
            "filters": {"f_segment": ["Small Business"]},
            "selections": {"by_category": ["Books"]},
        },
    }
    return (
        "Linked tables (Weeks 14-15)",
        LINKED,
        LINKED_MEASURES,
        LINKED_DIMS,
        LINKED_FILTERS,
        tiles,
        states,
    )


def linked_pages(frame: pd.DataFrame):
    """Pages with lookup fields: a page filter on a lookup field, a detail page and a tooltip page on lookup
    fields (one opened on Unknown), and calculations grouped by a lookup field."""
    measures = [
        *LINKED_MEASURES,
        {"id": "share", "op": "percent_of_total", "of": "revenue", "total": "all_rows"},
        {"id": "rank", "op": "rank", "of": "revenue", "ties": "skip"},
        {"id": "running", "op": "running_total", "of": "revenue"},
    ]
    tiles = [
        kpi("k_revenue", "revenue"),
        _t("by_segment", "bar", "Revenue by segment", measure="revenue", dimension="segment", tooltip="tip"),
        _t("share", "bar", "Share by category", measure="share", dimension="category"),
        _t("rank", "table", "Rank of countries", measures=["revenue", "rank"], dimension="country"),
        _t("running", "line", "Running total by month", measure="running", dimension="month"),
        _t("s_total", "kpi", "Revenue (second page)", measure="revenue", page="second"),
        _t("s_category", "bar", "Revenue by category (second page)", measure="revenue", dimension="category", page="second"),
        _t("d_total", "kpi", "Revenue of the segment", measure="revenue", page="details"),
        _t("d_category", "bar", "Orders by category", measure="orders", dimension="category", page="details"),
        _t("t_total", "kpi", "Revenue", measure="revenue", page="tip"),
        _t("t_buyers", "kpi", "Buyers", measure="buyers", page="tip"),
    ]  # fmt: skip
    pages = [
        {"id": "overview", "title": "Overview"},
        {
            "id": "second",
            "title": "Second",
            "filters": [{"id": "p_country", "field": "customers_unique.country", "kind": "category"}],
        },
        {"id": "details", "title": "Segment details", "kind": "detail", "field": "customers_unique.segment"},
        {"id": "tip", "title": "Segment tooltip", "kind": "tooltip", "field": "customers_unique.segment"},
    ]  # fmt: skip
    states = {
        "base": {},
        "second page, France and Unknown": {
            "page": "second",
            "filters": {"p_country": ["France", "Unknown"]},
        },
        "details of Unknown": _drill("by_segment", ["Unknown"], "overview", "details"),
        "details of Consumer under a category filter": _drill(
            "by_segment", ["Consumer"], "overview", "details", filters={"f_category": ["Games"]}
        ),
        "tooltip of Unknown": _drill("by_segment", ["Unknown"], "overview", "tip"),
        "tooltip of Corporate in a window": _drill(
            "by_segment", ["Corporate"], "overview", "tip", filters={"when": WINDOW}
        ),
    }
    return (
        "Linked tables on pages, with calculations (Weeks 14-15)",
        LINKED,
        measures,
        LINKED_DIMS,
        LINKED_FILTERS,
        tiles,
        states,
        pages,
    )


def linked_odd_keys(frame: pd.DataFrame):
    """Keys Studio matches exactly: a lookup row with no key (never matched: the sales with no customer stay
    Unknown, and NoKey is no group) and an empty-text key (matched by the sales whose key is empty). The products
    table comes from a file called order.parquet, so its name in the queries and the model is `order`, an SQL
    keyword."""
    measures = LINKED_MEASURES[:2]
    dims = [
        {"id": "segment", "field": "customers_unique.segment"},
        {"id": "category", "field": "order.category"},
    ]
    filters = [{"id": "f_segment", "field": "customers_unique.segment", "kind": "category"}]
    tiles = [
        kpi("k_revenue", "revenue"),
        _t("by_segment", "bar", "Revenue by segment", measure="revenue", dimension="segment"),
        _t("n_segment", "bar", "Orders by segment", measure="orders", dimension="segment"),
        _t("by_category", "bar", "Revenue by category", measure="revenue", dimension="category"),
    ]
    states = {
        "base": {},
        "segment Unknown": {"filters": {"f_segment": ["Unknown"]}},
        "segment of the empty key": {"filters": {"f_segment": ["EmptyKey"]}},
        "segment of the key-less lookup row": {"filters": {"f_segment": ["NoKey"]}},
    }
    return (
        "Linked tables with odd keys (review)",
        LINKED_ODD,
        measures,
        dims,
        filters,
        tiles,
        states,
    )


def comparisons_by_group(frame: pd.DataFrame):
    """18 Dec 2026: a comparison by date group (yoy and mom by month, previous period by quarter and month, year to
    date by month, yoy by year, a table of two of them) and two histograms. The states cut months in half with a date
    range, filter a category, and both. (No cards: dashboard 6 has them, and a card's previous period that starts
    before the Date table's first year is a limit of the card's own measure, not of this change.)"""
    measures = [
        {"id": "total", "op": "sum", "field": "amount"},
        {"id": "rows", "op": "count"},
        {"id": "yoy", "op": "yoy", "of": "total"},
        {"id": "mom", "op": "mom", "of": "total"},
        {"id": "before", "op": "previous_period", "of": "total"},
        {"id": "ytd", "op": "ytd", "of": "total"},
        {"id": "yoy_rows", "op": "yoy", "of": "rows"},
    ]
    tiles = [
        _t("yoy_month", "line", "Year on year by month", measure="yoy", dimension="month"),
        _t("mom_month", "line", "Month on month", measure="mom", dimension="month"),
        _t("before_quarter", "bar", "Previous quarter", measure="before", dimension="quarter"),
        _t("before_month", "line", "Previous month", measure="before", dimension="month"),
        _t("ytd_month", "line", "Year to date by month", measure="ytd", dimension="month"),
        _t("yoy_year", "bar", "Year on year by year", measure="yoy", dimension="year"),
        _t("grid", "table", "Grid", measures=["total", "yoy_rows", "ytd"], dimension="quarter"),
        _t("hist", "histogram", "Amounts", field="amount"),
        _t("hist_units", "histogram", "Units", field="quantity"),
    ]  # fmt: skip
    dims = [
        {"id": "region", "field": "region"},
        {"id": "month", "field": "order_date", "grain": "month"},
        {"id": "quarter", "field": "order_date", "grain": "quarter"},
        {"id": "year", "field": "order_date", "grain": "year"},
    ]
    regions = _regions(frame, 2)
    first = frame["order_date"].dropna().min().normalize()
    states = {
        "base": {},
        "a window across two years": {"filters": {"when": _range(frame, 45, 560)}},
        "a window that cuts months at both ends": {"filters": {"when": _range(frame, 400, 45)}},
        "a window ending mid-month in the latest year": {
            "filters": {
                "when": {"start": str((first + pd.Timedelta(days=100)).date()), "end": "2026-03-20"}
            }
        },
        "a window cutting March 2025 and March 2026": {
            "filters": {"when": {"start": "2025-03-15", "end": "2026-03-20"}}
        },
        "one region": {"filters": {"region": regions[:1]}},
        "two regions and a window": {
            "filters": {"region": regions, "when": _range(frame, 200, 450)}
        },
        "a window inside one year": {"filters": {"when": _range(frame, 60, 120)}},
    }
    return (
        "Comparisons by date group and a histogram (18 Dec 2026)",
        CLEAN,
        measures,
        dims,
        FILTERS,
        tiles,
        states,
    )


def comparisons_on_hard_data(frame: pd.DataFrame):
    """18 Dec 2026 on the hard data: undated rows (the Unknown month, n/a), missing and negative amounts, so a
    histogram has rows with no value that are no bin."""
    measures = [
        {"id": "total", "op": "sum", "field": "amount"},
        {"id": "rows", "op": "count"},
        {"id": "yoy", "op": "yoy", "of": "total"},
        {"id": "before", "op": "previous_period", "of": "rows"},
        {"id": "ytd", "op": "ytd", "of": "rows"},
    ]
    tiles = [
        _t("yoy_month", "line", "Year on year by month", measure="yoy", dimension="month"),
        _t("before_month", "line", "Previous month", measure="before", dimension="month"),
        _t("ytd_month", "line", "Year to date by month", measure="ytd", dimension="month"),
        _t("grid", "table", "Grid", measures=["total", "yoy", "ytd"], dimension="year"),
        _t("hist", "histogram", "Amounts", field="amount"),
        _t("hist_units", "histogram", "Units", field="quantity"),
    ]  # fmt: skip
    dims = [
        {"id": "month", "field": "order_date", "grain": "month"},
        {"id": "year", "field": "order_date", "grain": "year"},
    ]
    states = {
        "base": {},
        "unknown status": {"filters": {"status": ["Unknown"]}},
        "completed or unknown, in a window": {
            "filters": {"status": ["completed", "Unknown"], "when": _range(frame, 30, 300)}
        },
    }
    return (
        "Comparisons and histograms on the hard data (18 Dec 2026)",
        HARD,
        measures,
        dims,
        HARD_FILTERS,
        tiles,
        states,
    )


# --- 23 Dec 2026 (review of the comparisons by date group) -------------------------------------------------
# LEAP: the clean data moved 366 days earlier (1 Jan 2024 to mid 2025), so the first year is a leap year with
# rows on 29 February 2024, and a card's earlier period can start before the Date table's first day. North's rows
# of May 2024 have no amount (compare.leap_file): a month group with rows and no value.
LEAP = "leap"
CHANGES = [
    {"id": "total", "op": "sum", "field": "amount"},
    {"id": "rows", "op": "count"},
    {"id": "yoy", "op": "yoy", "of": "total"},
    {"id": "mom", "op": "mom", "of": "total"},
    {"id": "before", "op": "previous_period", "of": "total"},
    {"id": "ytd", "op": "ytd", "of": "total"},
]


def first_year_and_leap_day(frame: pd.DataFrame):
    """Cards whose earlier period starts before 1 January of the data's first year (Studio n/a), leap February
    by group and as a card, every comparison at every grain (month on month at quarter grain is n/a), year to
    date across a year boundary, a category filter and a selection with a date range."""
    tiles = [
        *[kpi(f"k_{m}", m) for m in ("yoy", "mom", "before", "ytd")],
        _t("by_region", "bar", "Revenue by region", measure="total", dimension="region"),
        _t("yoy_month", "line", "Year on year by month", measure="yoy", dimension="month"),
        _t("yoy_quarter", "bar", "Year on year by quarter", measure="yoy", dimension="quarter"),
        _t("mom_quarter", "bar", "Month on month by quarter", measure="mom", dimension="quarter"),
        _t("before_year", "bar", "Previous year", measure="before", dimension="year"),
        _t("ytd_year", "bar", "Year to date by year", measure="ytd", dimension="year"),
        _t("by_month", "table", "Months", measures=["total", "mom", "before", "ytd"], dimension="month"),
        _t("by_quarter", "table", "Quarters", measures=["before", "ytd"], dimension="quarter"),
    ]  # fmt: skip
    dims = [
        {"id": "region", "field": "region"},
        {"id": "month", "field": "order_date", "grain": "month"},
        {"id": "quarter", "field": "order_date", "grain": "quarter"},
        {"id": "year", "field": "order_date", "grain": "year"},
    ]
    regions = _regions(frame, 2)

    def between(start: str, end: str) -> dict:
        return {"start": start, "end": end}

    states = {
        "base": {},
        "15 Feb 2024 to 31 Dec 2024 (the reported card)": {
            "filters": {"when": between("2024-02-15", "2024-12-31")}
        },
        "15 Feb 2024 to 20 Mar 2024": {"filters": {"when": between("2024-02-15", "2024-03-20")}},
        "10 Jan 2024 to 20 Feb 2024": {"filters": {"when": between("2024-01-10", "2024-02-20")}},
        "1 Jan 2024 to 31 Jan 2024": {"filters": {"when": between("2024-01-01", "2024-01-31")}},
        "29 Feb 2024 to 31 Mar 2024": {"filters": {"when": between("2024-02-29", "2024-03-31")}},
        "February 2025": {"filters": {"when": between("2025-02-01", "2025-02-28")}},
        "1 Mar 2024 to 31 Mar 2024": {"filters": {"when": between("2024-03-01", "2024-03-31")}},
        "15 Nov 2024 to 20 Feb 2025": {"filters": {"when": between("2024-11-15", "2025-02-20")}},
        "2025 Q1 and one region": {
            "filters": {"when": between("2025-01-01", "2025-03-31"), "region": regions[:1]}
        },
        "1 Jul 2025 to 30 Sep 2025 (after the last row)": {
            "filters": {"when": between("2025-07-01", "2025-09-30")}
        },
        "North, whose May 2024 has no amounts": {
            "filters": {"when": between("2024-01-01", "2024-09-30"), "region": ["North"]}
        },
        "a region clicked, 15 Feb 2024 to 30 Apr 2025": {
            "filters": {"when": between("2024-02-15", "2025-04-30")},
            "selections": {"by_region": [regions[1]]},
        },
    }  # fmt: skip
    return (
        "First year, leap day and every grain (23 Dec 2026)",
        LEAP,
        CHANGES,
        dims,
        FILTERS,
        tiles,
        states,
    )


def linked_pages_with_comparisons(frame: pd.DataFrame):
    """Comparisons by month and quarter on the linked data (one year, 2025: year on year is n/a throughout), with
    a lookup-field filter, a click on a lookup bar, and a detail page of a segment that holds them.
    """
    measures = [
        *LINKED_MEASURES,
        {"id": "mom", "op": "mom", "of": "revenue"},
        {"id": "before", "op": "previous_period", "of": "orders"},
        {"id": "ytd", "op": "ytd", "of": "revenue"},
        {"id": "yoy", "op": "yoy", "of": "revenue"},
    ]
    tiles = [
        kpi("k_mom", "mom"),
        _t("by_segment", "bar", "Revenue by segment", measure="revenue", dimension="segment"),
        _t("months", "table", "Months", measures=["revenue", "mom", "before", "ytd", "yoy"], dimension="month"),
        _t("quarters", "bar", "Previous quarter", measure="before", dimension="quarter"),
        _t("d_months", "line", "Month on month of the segment", measure="mom", dimension="month", page="details"),
        _t("d_ytd", "table", "Year to date of the segment", measures=["ytd", "before"], dimension="quarter", page="details"),
        _t("d_mom", "kpi", "Month on month (card)", measure="mom", page="details"),
    ]  # fmt: skip
    dims = [*LINKED_DIMS, {"id": "quarter", "field": "sale_date", "grain": "quarter"}]
    pages = [
        {"id": "overview", "title": "Overview"},
        {"id": "details", "title": "Segment details", "kind": "detail", "field": "customers_unique.segment"},
    ]  # fmt: skip
    window = {"start": "2025-02-10", "end": "2025-08-20"}
    states = {
        "base": {},
        "segment Consumer": {"filters": {"f_segment": ["Consumer"]}},
        "a window and category Books": {"filters": {"when": window, "f_category": ["Books"]}},
        "click Corporate, window": {
            "filters": {"when": window},
            "selections": {"by_segment": ["Corporate"]},
        },
        "details of Consumer": _drill("by_segment", ["Consumer"], "overview", "details"),
        "details of Unknown in a window": _drill(
            "by_segment", ["Unknown"], "overview", "details", filters={"when": window}
        ),
    }
    return (
        "Linked tables and a detail page with comparisons (23 Dec 2026)",
        LINKED,
        measures,
        dims,
        LINKED_FILTERS,
        tiles,
        states,
        pages,
    )


BUILDERS = [
    every_measure,
    missing_values,
    two_currencies,
    refunds,
    top_n_and_sorting,
    calculations,
    intermediate_charts,
    advanced_charts,
    charts_on_hard_data,
    pages_and_drill_through,
    pages_on_hard_data,
    linked_tables,
    linked_pages,
    linked_odd_keys,
    comparisons_by_group,
    comparisons_on_hard_data,
    first_year_and_leap_day,
    linked_pages_with_comparisons,
]
KINDS = [
    CLEAN,
    HARD,
    HARD,
    HARD,
    CLEAN,
    CLEAN,
    CLEAN,
    CLEAN,
    HARD,
    CLEAN,
    HARD,
    LINKED,
    LINKED,
    LINKED_ODD,
    CLEAN,
    HARD,
    LEAP,
    LINKED,
]  # each one's dataset


def spec_for(build, dataset: dict, frame: pd.DataFrame, linked: dict | None = None):
    """(title, kind, spec dict, states) for one builder. A builder may also return pages (Week 13); each
    page's tiles are then laid out from the top of that page. `linked`: the spec of the dashboard as created,
    whose linked tables a linked builder uses."""
    title, kind, measures, dims, filters, tiles, states, *more = build(frame)
    spec = {
        "spec_version": 1,
        "dataset": dataset,
        "main_date": "order_date",
        "measures": measures,
        "dimensions": dims,
        "filters": filters,
        "tiles": tiles,
        "layout": _layout(tiles),
    }
    if more:
        on = [[t for t in tiles if t.get("page") == p["id"] or (n == 0 and not t.get("page"))] for n, p in enumerate(more[0])]  # fmt: skip
        spec |= {"spec_version": 2, "pages": more[0], "layout": [x for group in on for x in _layout(group)]}  # fmt: skip
    if kind in (LINKED, LINKED_ODD):  # Weeks 14-15: the tables come from the dashboard as created
        spec |= {"spec_version": 3, "main_date": "sale_date", "tables": linked["tables"]}
        spec["relationships"] = linked["relationships"]
    return title, kind, spec, states
