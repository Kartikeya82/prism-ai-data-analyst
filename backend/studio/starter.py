"""A first dashboard from the dataset's profile, by rule: three totals, a trend by month, a breakdown
by the most useful category and, where there is a column with many values, its top ten. Four to six
tiles; fewer when the data has no dates, categories or numbers to use. No model is involved.
"""

from backend.studio.spec import SPEC_VERSION

MONEY = ("amount", "revenue", "sales", "total", "price", "cost", "profit")


def _number(columns: list[dict]) -> str | None:
    numbers = [c["name"] for c in columns if c["type"] == "numeric"]
    return next(
        (n for w in MONEY for n in numbers if w in n.lower()), numbers[0] if numbers else None
    )


def _main_date(columns: list[dict]) -> str | None:
    dates = [c["name"] for c in columns if c["type"] == "datetime"]
    return next(
        (d for w in ("order", "created", "sale") for d in dates if w in d.lower()),
        dates[0] if dates else None,
    )


def _categories(columns: list[dict]) -> tuple[str | None, str | None]:
    """The column to break down by (a few values) and one to rank (many values)."""
    text = [c for c in columns if c["type"] == "categorical"]
    few = sorted(
        (c for c in text if 2 <= c.get("distinct", 2) <= 30),
        key=lambda c: (abs(c.get("distinct", 4) - 4), c["name"]),
    )
    many = [c for c in text if c.get("distinct", 0) > 30]
    return (few[0]["name"] if few else None), (many[0]["name"] if many else None)


def build(dataset: dict, profile: dict) -> dict:
    """`dataset` is a DatasetRef as a dict; `profile` comes from profile.build. Returns a spec as a dict."""
    columns = profile["columns"]
    number, date = _number(columns), _main_date(columns)
    by, many = _categories(columns)
    measures, tiles, dimensions, filters = [], [], [], []
    if number:
        measures += [
            {"id": "total", "op": "sum", "field": number},
            {"id": "average", "op": "average", "field": number},
        ]
    measures.append({"id": "rows", "op": "count"})
    main = "total" if number else "rows"
    label = f"Total {number}" if number else "Rows"
    tiles.append({"id": "kpi_total", "kind": "kpi", "measure": main, "title": label})
    if number:
        tiles.append({"id": "kpi_rows", "kind": "kpi", "measure": "rows", "title": "Rows"})
        tiles.append(
            {"id": "kpi_average", "kind": "kpi", "measure": "average", "title": f"Average {number}"}
        )
    wide = [
        {"tile": t["id"], "x": 4 * n, "y": 0, "w": 4 if number else 3, "h": 2}
        for n, t in enumerate(tiles)
    ]
    layout = list(wide)
    y = 2
    if date:
        dimensions.append({"id": "by_month", "field": date, "grain": "month"})
        tiles.append(
            {
                "id": "trend",
                "kind": "line",
                "measure": main,
                "dimension": "by_month",
                "title": f"{label} by month",
            }
        )
        filters.append({"id": "when", "field": date, "kind": "date"})
    if by:
        dimensions.append({"id": "by_category", "field": by})
        tiles.append(
            {
                "id": "breakdown",
                "kind": "bar",
                "measure": main,
                "dimension": "by_category",
                "title": f"{label} by {by}",
            }
        )
        filters.append({"id": "pick", "field": by, "kind": "category"})
    charts = [t for t in tiles if t["kind"] in ("line", "bar")]
    for n, tile in enumerate(charts):
        layout.append(
            {
                "tile": tile["id"],
                "x": 6 * n if len(charts) > 1 else 0,
                "y": y,
                "w": 6 if len(charts) > 1 else 12,
                "h": 4,
            }
        )
    if charts:
        y += 4
    if many:
        dimensions.append({"id": "top_many", "field": many, "top": 10, "sort": "value_desc"})
        tiles.append(
            {
                "id": "ranking",
                "kind": "table",
                "measures": [main],
                "dimension": "top_many",
                "title": f"Top 10 {many}",
            }
        )
        layout.append({"tile": "ranking", "x": 0, "y": y, "w": 12, "h": 5})
    return {
        "spec_version": SPEC_VERSION,
        "dataset": dataset,
        "main_date": date,
        "measures": measures,
        "dimensions": dimensions,
        "filters": filters,
        "tiles": tiles,
        "layout": layout,
        "pages": [{"id": "page1", "title": "Page 1"}],
        "hierarchies": [],
    }
