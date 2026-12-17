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
]
KINDS = [CLEAN, HARD, HARD, HARD, CLEAN, CLEAN, CLEAN, CLEAN, HARD]  # the dataset each one runs on


def spec_for(build, dataset: dict, frame: pd.DataFrame):
    """(title, kind, spec dict, states) for one builder."""
    title, kind, measures, dims, filters, tiles, states = build(frame)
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
    return title, kind, spec, states
