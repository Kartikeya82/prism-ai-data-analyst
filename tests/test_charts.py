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


def test_a_sql_result_gets_a_line_or_bars_by_rule():
    from backend.analytics.charts.selector import sql_charts

    days = [["2025-01-0%d" % d, 10.0 + d] for d in range(1, 6)]
    line = sql_charts(["date", "total"], days, 5)
    assert [c["kind"] for c in line] == ["line"] and line[0]["validation"]["status"] == "pass"
    iso = [[f"2025-01-0{d}T00:00:00.000", 10.0 + d] for d in range(1, 6)]
    assert sql_charts(["date", "total"], iso, 5)[0]["kind"] == "line"
    bars = sql_charts(["region", "total"], [["West", 3], ["East", 2]], 2)
    assert [c["kind"] for c in bars] == ["bar"] and bars[0]["validation"]["status"] == "pass"


def test_no_chart_for_other_shapes_or_partial_rows():
    from backend.analytics.charts.selector import sql_charts

    assert sql_charts(["total"], [[1], [2]], 2) == []  # one column
    assert sql_charts(["a", "b"], [["x", "y"], ["z", "w"]], 2) == []  # nothing to draw
    assert sql_charts(["region", "total"], [["West", 3], ["East", 2]], 9) == []  # not all rows
    assert sql_charts(["day", "total"], [["2025-01-01", 1], ["2025-01-01", 2]], 2) == []  # repeated
    assert sql_charts(["region", "total"], [["West", True], ["East", False]], 2) == []


def test_a_long_series_is_worded_by_rule_from_every_row():
    from orchestration.response.findings import sql_finding

    rows = [[f"2025-01-{d:02d}T00:00:00.000", float(d % 7 + 1)] for d in range(1, 29)]
    rows[20][1] = 99.0
    said = sql_finding(["date", "total"], rows, 28, 20)
    assert "28 rows from 2025-01-01 to 2025-01-28" in said and "Highest 99 on 2025-01-21" in said
    assert sql_finding(["date", "total"], rows[:10], 10, 20) is None  # the model sees all of it
    assert sql_finding(["date", "total"], rows, 99, 20) is None  # rows are not the whole result
    by = sql_finding(["region", "n"], [[f"r{i}", i] for i in range(25)], 25, 20)
    assert "highest r24 at 24, lowest r0 at 0" in by


def test_dates_a_label_and_a_number_draw_one_line_per_label():
    from backend.analytics.charts.selector import sql_charts
    from orchestration.response.findings import sql_finding

    rows = [
        [f"2025-{m:02d}-01T00:00:00.000", r, float(m * (2 if r == "West" else 1))]
        for m in range(1, 13)
        for r in ("West", "East")
    ]
    made = sql_charts(["month", "region", "total"], rows, len(rows))
    assert [c["kind"] for c in made] == ["line"] and len(made[0]["figure"]["data"]) == 2
    assert made[0]["validation"]["status"] == "pass"
    said = sql_finding(["month", "region", "total"], rows, len(rows), 20)
    assert (
        "24 rows from 2025-01-01 to 2025-12-01" in said
        and "Highest 24 for West on 2025-12-01" in said
    )
    repeated = rows + [rows[0]]
    assert sql_charts(["month", "region", "total"], repeated, len(repeated)) == []


def test_two_numbers_draw_a_scatter_when_there_are_enough_rows():
    from backend.analytics.charts.selector import sql_charts

    rows = [[float(i), float(i * i)] for i in range(30)]
    made = sql_charts(["units", "revenue"], rows, 30)
    assert [c["kind"] for c in made] == ["scatter"] and made[0]["validation"]["status"] == "pass"
    assert sql_charts(["units", "revenue"], rows[:5], 5) == []


def test_the_answer_says_when_the_chart_is_not_what_was_asked_for():
    from orchestration.response.findings import chart_note

    assert chart_note("pie chart of sales", ["bar"]) == "Prism draws bars, not pie charts."
    assert "No chart was drawn" in chart_note("plot the rows", [])
    assert chart_note("plot the rows", ["line"]) is None
    assert chart_note("total revenue", []) is None
