"""SQL questions of the known-answer set. The expected answer of each is worked out here with pandas
straight from the CSV, never typed in and never taken from Prism."""

import pandas as pd

MEASURES = {
    "revenue": "revenue",
    "units sold": "units_sold",
    "unit price": "unit_price",
    "discount": "discount_pct",
}
GROUPS = {
    "region": "region",
    "product category": "product_category",
    "customer segment": "customer_segment",
    "sales rep": "sales_rep",
    "product name": "product_name",
}


def _group(column: str, how: str, measure: str):
    return lambda df: df.groupby(column)[measure].agg(how).reset_index().to_numpy().tolist()


def _scalar(function):
    return lambda df: [[function(df)]]


def sql_questions() -> list[dict]:
    """[{id, question, kind: "sql", truth: df -> list of rows}]"""
    found = []

    def add(question: str, truth) -> None:
        found.append(
            {"id": f"sql-{len(found) + 1:02d}", "question": question, "kind": "sql", "truth": truth}
        )

    for phrase, column in (("revenue", "revenue"), ("units sold", "units_sold")):
        for label, group in GROUPS.items():
            add(f"total {phrase} by {label}", _group(group, "sum", column))
    for phrase, column in (
        ("revenue", "revenue"),
        ("unit price", "unit_price"),
        ("discount", "discount_pct"),
    ):
        for label, group in list(GROUPS.items())[:3]:
            add(f"average {phrase} by {label}", _group(group, "mean", column))
    for label, group in list(GROUPS.items())[:3]:
        add(
            f"how many orders per {label}",
            lambda df, g=group: df.groupby(g).size().reset_index().to_numpy().tolist(),
        )
    add(
        "top 3 regions by total revenue",
        lambda df: df.groupby("region")["revenue"]
        .sum()
        .nlargest(3)
        .reset_index()
        .to_numpy()
        .tolist(),
    )
    add(
        "top 5 product names by units sold",
        lambda df: df.groupby("product_name")["units_sold"]
        .sum()
        .nlargest(5)
        .reset_index()
        .to_numpy()
        .tolist(),
    )
    add(
        "which sales rep has the highest total revenue",
        lambda df: df.groupby("sales_rep")["revenue"]
        .sum()
        .nlargest(1)
        .reset_index()
        .to_numpy()
        .tolist(),
    )
    add("what is the total revenue", _scalar(lambda df: df["revenue"].sum()))
    add("what is the average unit price", _scalar(lambda df: df["unit_price"].mean()))
    add("how many orders are there", _scalar(lambda df: len(df)))
    add("how many orders were returned", _scalar(lambda df: int(df["returned"].sum())))
    add("what is the highest revenue of any order", _scalar(lambda df: df["revenue"].max()))
    add("what is the lowest unit price", _scalar(lambda df: df["unit_price"].min()))
    add("how many different products are there", _scalar(lambda df: df["product_name"].nunique()))
    add(
        "total revenue for the East region",
        _scalar(lambda df: df.loc[df["region"] == "East", "revenue"].sum()),
    )
    add(
        "how many orders have more than 20 units sold",
        _scalar(lambda df: int((df["units_sold"] > 20).sum())),
    )
    add(
        "average revenue of returned orders",
        _scalar(lambda df: df.loc[df["returned"], "revenue"].mean()),
    )
    add(
        "total revenue for the Corporate segment in the West region",
        _scalar(
            lambda df: df.loc[
                (df["customer_segment"] == "Corporate") & (df["region"] == "West"), "revenue"
            ].sum()
        ),
    )
    add(
        "how many orders were placed in 2024",
        _scalar(lambda df: int((pd.to_datetime(df["order_date"]).dt.year == 2024).sum())),
    )
    return found
