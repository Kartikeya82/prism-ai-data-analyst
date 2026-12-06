import json
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import pytest

from backend.analytics.charts import plotly_charts as charts
from backend.analytics.charts.selector import charts_for
from backend.analytics.eda.categorical import analyse_categorical
from backend.analytics.eda.correlation import correlation_matrix
from backend.analytics.eda.distribution import analyse_distribution
from backend.analytics.validation.verifier import verify_chart
from backend.data.schema import typed, typed_table

CSV = Path(__file__).parent.parent / "data" / "retail_sales.csv"


@pytest.fixture(scope="module")
def sales():
    return typed_table(CSV)


@pytest.mark.parametrize(
    "build",
    [
        lambda f: charts.plot_histogram(f, "revenue"),
        lambda f: charts.plot_boxplot(f, "revenue"),
        lambda f: charts.plot_boxplot(f, "revenue", group_by="region"),
        lambda f: charts.plot_scatter(f, "units_sold", "revenue"),
        lambda f: charts.plot_scatter(f, "units_sold", "revenue", color="region", line=False),
        lambda f: charts.plot_heatmap(f),
        lambda f: charts.plot_bar(f, "region"),
        lambda f: charts.plot_bar(f, "region", "revenue"),
        lambda f: charts.plot_bar(f, "region", "revenue", agg="mean"),
    ],
    ids=["hist", "box", "boxes", "scatter", "coloured", "heat", "count", "sum", "mean"],
)
def test_each_chart_is_a_plotly_figure_that_matches_the_data(sales, build):
    chart = build(sales)

    go.Figure(chart["figure"])  # refuses anything Plotly would not understand
    verdict = verify_chart(sales, chart)
    assert verdict["status"] == "pass", verdict["discrepancies"]
    assert verdict["checked_values"]
    assert "bdata" not in json.dumps(chart["figure"], allow_nan=False)


def test_histogram_labels_and_hover(sales):
    figure = charts.plot_histogram(sales, "revenue")["figure"]
    assert figure["layout"]["xaxis"]["title"]["text"] == "revenue"
    assert figure["layout"]["yaxis"]["title"]["text"] == "Count"
    assert all(trace["hovertemplate"] for trace in figure["data"])
    assert sum(figure["data"][0]["y"]) == 50000


@pytest.mark.parametrize(
    "build, damage",
    [
        (lambda f: charts.plot_histogram(f, "revenue"), lambda d: d[0]["y"].__setitem__(0, -1)),
        (lambda f: charts.plot_boxplot(f, "revenue"), lambda d: d[0]["median"].__setitem__(0, 0)),
        (lambda f: charts.plot_scatter(f, "units_sold", "revenue"), lambda d: d[0]["y"].pop()),
        (lambda f: charts.plot_heatmap(f), lambda d: d[0]["z"][0].__setitem__(1, 0.123)),
        (lambda f: charts.plot_bar(f, "region"), lambda d: d[0]["y"].__setitem__(0, 1)),
    ],
    ids=["hist", "box", "scatter", "heat", "bar"],
)
def test_a_changed_figure_fails_its_check(sales, build, damage):
    chart = build(sales)
    damage(chart["figure"]["data"])
    assert verify_chart(sales, chart)["status"] == "fail"


def test_names_from_the_data_are_escaped():
    frame = typed(pd.DataFrame({"<b>": ['<a href="x">y</a>', "plain", "plain"]}))
    chart = charts.plot_bar(frame, "<b>")
    assert "<" not in json.dumps(chart["figure"]["data"][0]["x"])
    assert "<b>" not in chart["figure"]["layout"]["xaxis"]["title"]["text"]
    assert verify_chart(frame, chart)["status"] == "pass"


def test_scatter_draws_the_same_points_and_not_too_many(sales):
    first, second = (charts.plot_scatter(sales, "units_sold", "revenue") for _ in range(2))
    assert first == second and len(first["figure"]["data"][0]["x"]) <= 5000
    assert "rows drawn" in first["title"]


def test_the_selector(sales):
    kinds = lambda tool, output: [c["kind"] for c in charts_for(tool, sales, output)]
    assert kinds("analyse_distribution", analyse_distribution(sales, "revenue")) == [
        "histogram",
        "box",
    ]
    assert kinds("compute_correlation_matrix", correlation_matrix(sales)) == ["heatmap", "scatter"]
    assert kinds("compute_correlation", {"x": "units_sold", "y": "revenue"}) == ["scatter"]
    assert kinds("analyse_categorical", analyse_categorical(sales, "region")) == ["bar"]
    assert kinds("describe_dataset", {}) == []


def test_a_missing_value_stays_out_of_a_scatter():
    frame = pd.DataFrame({"x": [1.0, np.nan, 3.0], "y": [1.0, 2.0, 5.0]})
    chart = charts.plot_scatter(frame, "x", "y")
    assert chart["figure"]["data"][0]["x"] == [1.0, 3.0]
    assert verify_chart(frame, chart)["status"] == "pass"
