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


BUILDERS = [every_measure, missing_values, two_currencies, refunds, top_n_and_sorting]
KINDS = [CLEAN, HARD, HARD, HARD, CLEAN]  # which benchmark dataset each one runs on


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
