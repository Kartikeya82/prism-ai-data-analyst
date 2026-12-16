"""A first dashboard from the dataset's columns, by rule. Week 1 makes the smallest useful one: a
total, a breakdown by the first category column, and a filter on it. Week 5 grows this to 4-6 tiles.
"""

from backend.studio.spec import SPEC_VERSION


def minimal(dataset: dict) -> dict:
    """`dataset` is a DatasetRef as a dict. Returns a spec as a dict."""
    columns = dataset["columns"]
    number = next((c["name"] for c in columns if c["type"] == "numeric"), None)
    category = next((c["name"] for c in columns if c["type"] == "categorical"), None)
    measure = (
        {"id": "total", "op": "sum", "field": number} if number else {"id": "rows", "op": "count"}
    )
    label = f"Total {number}" if number else "Rows"
    spec = {
        "spec_version": SPEC_VERSION,
        "dataset": dataset,
        "measures": [measure],
        "dimensions": [],
        "filters": [],
        "tiles": [{"id": "kpi", "kind": "kpi", "measure": measure["id"], "title": label}],
        "layout": [{"tile": "kpi", "x": 0, "y": 0, "w": 3, "h": 2}],
    }
    if category:
        spec["dimensions"].append({"id": "by", "field": category})
        spec["filters"].append({"id": "pick", "field": category, "kind": "category"})
        spec["tiles"].append(
            {
                "id": "bars",
                "kind": "bar",
                "measure": measure["id"],
                "dimension": "by",
                "title": f"{label} by {category}",
            }
        )
        spec["layout"].append({"tile": "bars", "x": 3, "y": 0, "w": 6, "h": 4})
    return spec
