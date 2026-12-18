"""The known-answer requests for Studio's plain-English edits (Studio plan, Week 5).

Each is a request made on the starter dashboard of one or both benchmark datasets, with what must
come back: a patch (and any filter values to set), a question with choices, or a sentence saying why
not. A request a rule can answer must make no model call. Where the model is the one to answer, `model`
is the reply it is stood in for: hand-written tool calls in the form the model returns them, so that the
tests are the same offline and in CI; a live smoke test is in docs/studio-decisions.md.

`{this_year}` and `{last_year}` are filled in when the test runs.
"""


def patch(*ops, state=None, model=None, on="both"):
    return {"expect": {"patch": list(ops), "state": state}, "model": model, "on": on}


def ask(question: str, *choices: str, on="both", model=None):
    return {"expect": {"ask": question, "choices": list(choices)}, "model": model, "on": on}


def none(message: str, on="both", model=None):
    return {"expect": {"none": message}, "model": model, "on": on}


def change(part: str, id: str, /, **value):
    return {"op": "change", "kind": part, "id": id, "value": value}


def add(part: str, id: str, /, **value):
    return {"op": "add", "kind": part, "id": id, "value": value}


def remove(part: str, id: str, /):
    return {"op": "remove", "kind": part, "id": id}


def calls(*ops):
    """The model's reply: one propose_patch call carrying these operations."""
    return {"tool_calls": [{"name": "propose_patch", "arguments": {"ops": list(ops)}}]}


YEAR = {"start": "{this_year}-01-01", "end": "{this_year}-12-31"}
LAST = {"start": "{last_year}-01-01", "end": "{last_year}-12-31"}
STATUS_KEEP = {"filters": {"status": ["completed"]}}

REQUESTS = {
    # chart type
    'change "Total amount by month" to a bar chart': patch(change("tile", "trend", kind="bar")),
    "make the line chart a table": patch(
        change("tile", "trend", kind="table", measure=None, measures=["total"])
    ),
    "turn the table into a bar chart": patch(
        change("tile", "ranking", kind="bar", measure="total", measures=[])
    ),
    "turn the bar chart into a line chart": none("not grouped by year, quarter or month"),
    "make the number tile a bar chart": ask(
        "Which tile?", "Total amount", "Rows", "Average amount"
    ),
    # names
    'rename "Rows" to "Order count"': patch(change("tile", "kpi_rows", title="Order count")),
    'rename the bar chart to "Sales by status"': patch(
        change("tile", "breakdown", title="Sales by status")
    ),
    'rename the line chart as "Monthly trend"': patch(
        change("tile", "trend", title="Monthly trend")
    ),
    # filters
    "add a filter on product": patch(add("filter", "product", field="product", kind="category")),
    "add a filter for shipment_date": patch(
        add("filter", "shipment_date", field="shipment_date", kind="date")
    ),
    "add a filter on date": ask(
        "Which column do you mean by 'date'?", "order_date", "shipment_date", "delivery_date"
    ),
    "add a filter on order_date": none("already a filter on 'order_date'"),
    "add a filter on colour": none("no column that matches"),
    "remove the order_date filter": patch(remove("filter", "when")),
    "remove the filter on order_date": patch(remove("filter", "when")),
    "remove the shipment_date filter": none("no filter on 'shipment_date'"),
    # tiles
    "remove the rows tile": patch(remove("tile", "kpi_rows")),
    "delete the table": patch(remove("tile", "ranking")),
    "remove the pie chart": none(
        "no pie chart", model={"content": "There is no pie chart on this dashboard."}
    ),
    # the Week 11 charts (chart_rules.py): added by rule, no model call
    "area chart of revenue by month": patch(
        add(
            "tile",
            "area_by_month",
            kind="area",
            title="Total amount by month",
            measure="total",
            dimension="by_month",
        )
    ),
    "combo chart of revenue and orders by month": patch(
        add(
            "tile",
            "combo_by_month",
            kind="combo",
            title="Total amount and Rows by month",
            measures=["total", "rows"],
            dimension="by_month",
        )
    ),
    "scatter of revenue against orders by product": patch(
        add("dimension", "by_product", field="product"),
        add(
            "tile",
            "scatter_by_product",
            kind="scatter",
            title="Total amount against Rows by product",
            measures=["total", "rows"],
            dimension="by_product",
        ),
    ),
    "histogram of amount": patch(
        add(
            "tile",
            "histogram_of_amount",
            kind="histogram",
            title="Distribution of amount",
            field="amount",
        )
    ),
    "add a pie chart of revenue by product": none("a pie shows at most 8"),
    "add a stacked bar of revenue by region": none("needs two dimensions"),
    "scatter of revenue by product": none("needs two measures"),
    # the Week 12 charts (chart_rules.py): added by rule, no model call
    "waterfall of revenue by status from 2025 to 2026": patch(
        add("dimension", "by_status", field="status"),
        add(
            "tile",
            "waterfall_total",
            kind="waterfall",
            measure="total",
            dimension="by_status",
            periods=[
                {"label": "2025", "start": "2025-01-01", "end": "2025-12-31"},
                {"label": "2026", "start": "2026-01-01", "end": "2026-12-31"},
            ],
            title="Change in Total amount by status, 2025 to 2026",
        ),
    ),
    "waterfall of revenue by status": none("compares two periods"),
    "waterfall of average amount by status from 2025 to 2026": none("must be a total or a count"),
    "funnel of orders by status with stages completed, cancelled": patch(
        add("dimension", "by_status", field="status"),
        add(
            "tile",
            "funnel_by_status",
            kind="funnel",
            measure="rows",
            dimension="by_status",
            stages=["completed", "cancelled"],
            title="Rows by stage of status",
        ),
    ),
    "funnel of orders by status": none("needs its stages in order"),
    "funnel of orders by status with stages completed, refunded": none("'refunded' is not a value"),
    "treemap of revenue by product": patch(
        add("dimension", "by_product", field="product"),
        add(
            "tile",
            "treemap_by_product",
            kind="treemap",
            title="Total amount by product",
            measure="total",
            dimension="by_product",
        ),
    ),
    "small multiples of revenue by month and status": patch(
        add("dimension", "by_status", field="status"),
        add(
            "tile",
            "small_multiples_by_month",
            kind="small_multiples",
            title="Total amount by month and status",
            measure="total",
            dimension="by_month",
            series="by_status",
        ),
    ),
    "small multiples of revenue by status and product": none("at most 12 panels"),
    "gauge of revenue against 1,000,000": patch(
        add(
            "tile",
            "gauge_total",
            kind="gauge",
            title="Total amount against its target",
            measure="total",
            target=1000000.0,
        ),
    ),
    "gauge of revenue against orders": patch(
        add(
            "tile",
            "gauge_total",
            kind="gauge",
            title="Total amount against its target",
            measures=["total", "rows"],
        ),
    ),
    "gauge of revenue": none("needs a target"),
    "bullet chart of revenue against 50k by status": patch(
        add("dimension", "by_status", field="status"),
        add(
            "tile",
            "bullet_total",
            kind="bullet",
            title="Total amount against target by status",
            measure="total",
            target=50000.0,
            dimension="by_status",
        ),
    ),
    "box plot of amount by status": patch(
        add("dimension", "by_status", field="status"),
        add(
            "tile",
            "box_plot_amount",
            kind="box_plot",
            title="Spread of amount by status",
            field="amount",
            dimension="by_status",
        ),
    ),
    "box plot of amount by product": none("at most 12 boxes"),
    "sankey of revenue by status": none("needs two dimensions"),
    "make the bar chart a pie chart": patch(change("tile", "breakdown", kind="pie")),
    "make the line chart an area chart": patch(change("tile", "trend", kind="area")),
    # grain
    "change the grain to quarter": patch(change("dimension", "by_month", grain="quarter")),
    "group dates by year": patch(change("dimension", "by_month", grain="year")),
    "change the grain to month": none("already grouped by month"),
    # top N
    "show top 5 products": patch(change("dimension", "top_many", top=5, sort="value_desc")),
    "show the top 3 products": patch(change("dimension", "top_many", top=3, sort="value_desc")),
    "show top products": ask("How many?", "Top 5", "Top 10", "Top 20"),
    "show the most popular products": ask("How many?", "Top 5", "Top 10", "Top 20"),
    # values
    "show only this year": ask(
        "Which date do you mean?", "order_date (the main date)", "shipment_date", "delivery_date"
    ),
    "only last year using shipment_date": patch(
        add("filter", "shipment_date", field="shipment_date", kind="date"),
        state={"filters": {"shipment_date": LAST}},
    ),
    "only this year using order_date": patch(state={"filters": {"when": YEAR}}),
    "profit this year excluding cancelled orders": ask(
        "Which date do you mean?", "order_date (the main date)", "shipment_date", "delivery_date"
    ),
    "exclude negative amount": none("negative amounts cannot be left out"),
    # calculations (Week 10): by rule, so no model call
    "show total amount vs last year": patch(
        add("measure", "total_yoy", op="yoy", of="total"),
        add(
            "tile",
            "total_yoy_trend",
            kind="line",
            title="amount vs last year",
            measure="total_yoy",
            dimension="by_month",
        ),
    ),
    "year over year": patch(
        add("measure", "total_yoy", op="yoy", of="total"),
        add(
            "tile",
            "total_yoy_trend",
            kind="line",
            title="amount vs last year",
            measure="total_yoy",
            dimension="by_month",
        ),
    ),
    "show rows month on month": patch(
        add("measure", "rows_mom", op="mom", of="rows"),
        add(
            "tile",
            "rows_mom_trend",
            kind="line",
            title="rows vs last month",
            measure="rows_mom",
            dimension="by_month",
        ),
    ),
    "compare amount to the previous period": patch(
        add("measure", "total_previous_period", op="previous_period", of="total"),
        add(
            "tile",
            "total_previous_period_trend",
            kind="line",
            title="amount vs the previous period",
            measure="total_previous_period",
            dimension="by_month",
        ),
    ),
    "year to date amount": patch(
        add("measure", "total_ytd", op="ytd", of="total"),
        add(
            "tile",
            "total_ytd_trend",
            kind="line",
            title="amount year to date",
            measure="total_ytd",
            dimension="by_month",
        ),
    ),
    "show the share of amount by status": patch(
        add("dimension", "by_status", field="status"),
        add(
            "measure", "total_percent_of_total", op="percent_of_total", of="total", total="all_rows"
        ),
        add(
            "tile",
            "total_percent_of_total_bars",
            kind="bar",
            title="Share of amount",
            measure="total_percent_of_total",
            dimension="by_status",
        ),
    ),
    "percent of amount by status ignoring the filters": patch(
        add("dimension", "by_status", field="status"),
        add(
            "measure",
            "total_percent_of_total",
            op="percent_of_total",
            of="total",
            total="ignore_dimension",
        ),
        add(
            "tile",
            "total_percent_of_total_bars",
            kind="bar",
            title="Share of amount",
            measure="total_percent_of_total",
            dimension="by_status",
        ),
    ),
    "cumulative amount by month": patch(
        add("measure", "total_running_total", op="running_total", of="total"),
        add(
            "tile",
            "total_running_total_trend",
            kind="line",
            title="Running total of amount",
            measure="total_running_total",
            dimension="by_month",
        ),
    ),
    "show a running total of amount by status": patch(
        add("dimension", "by_status", field="status"),
        add("measure", "total_running_total", op="running_total", of="total"),
        add(
            "tile",
            "total_running_total_bars",
            kind="bar",
            title="Running total of amount",
            measure="total_running_total",
            dimension="by_status",
        ),
    ),
    "rank products by amount": patch(
        add("measure", "total_rank", op="rank", of="total", ties="skip"),
        add(
            "tile",
            "total_rank_table",
            kind="table",
            title="Rank by amount",
            measures=["total", "total_rank"],
            dimension="top_many",
        ),
    ),
    "rank products by amount with dense ranks": patch(
        add("measure", "total_rank", op="rank", of="total", ties="dense"),
        add(
            "tile",
            "total_rank_table",
            kind="table",
            title="Rank by amount",
            measures=["total", "total_rank"],
            dimension="top_many",
        ),
    ),
    "share of amount by colour": none("no column that matches"),
    "rank by amount": none("Say what to break it down by"),
    # model-answered
    "add a KPI for the average order quantity": (lambda ops: patch(*ops, model=calls(*ops)))(
        [
            add("measure", "avg_qty", op="average", field="quantity"),
            add("tile", "kpi_avg_qty", kind="kpi", title="Average quantity", measure="avg_qty"),
        ]
    ),
    "show quantity by status as a bar chart": (lambda ops: patch(*ops, model=calls(*ops)))(
        [
            add("measure", "sum_qty", op="sum", field="quantity"),
            add("dimension", "by_status", field="status"),
            add(
                "tile",
                "qty_by_status",
                kind="bar",
                title="Quantity by status",
                measure="sum_qty",
                dimension="by_status",
            ),
        ]
    ),
    "add a table of orders by region": (lambda ops: patch(*ops, model=calls(*ops)))(
        [
            add("dimension", "by_region", field="region"),
            add(
                "tile",
                "orders_by_region",
                kind="table",
                title="Orders by region",
                measures=["rows"],
                dimension="by_region",
            ),
        ]
    ),
    "how many distinct products are there?": none(
        "40 or 5,187", model={"content": "There are 40 or 5,187 products, depending on the data."}
    ),
    "profit this year using order_date": none(
        "no profit column", model={"content": "This data has no profit column."}, on="clean"
    ),
    # model output that must be refused
    "add a tile for profit": none(
        "would not work",
        model=calls(
            add("measure", "profit", op="sum", field="profit"),
            add("tile", "profit_kpi", kind="kpi", title="Profit", measure="profit"),
        ),
    ),
    "how does revenue split, as a pie?": none(  # a pie with no dimension: the spec refuses it
        "would not work", model=calls(add("tile", "pie", kind="pie", title="Pie", measure="total"))
    ),
    "add a measure nobody sees": none(
        "no tile would show it", model=calls(add("measure", "spare", op="count"))
    ),
    "delete everything": none(
        "cannot do", model={"tool_calls": [{"name": "drop_all", "arguments": {"id": "all"}}]}
    ),
    "make it better": none(
        "cannot do",
        model={"tool_calls": [{"name": "propose_patch", "arguments": {"ops": "everything"}}]},
    ),
}

# Dataset-specific answers (the hard data has misspelled regions and a negative amount).
ONLY = {
    "clean": {
        "sankey of orders by status and currency": patch(
            add("dimension", "by_status", field="status"),
            add("dimension", "by_currency", field="currency"),
            add(
                "tile",
                "sankey_by_status",
                kind="sankey",
                title="Rows by status and currency",
                measure="rows",
                dimension="by_status",
                series="by_currency",
            ),
        ),
        "add a donut chart of orders by currency": patch(
            add("dimension", "by_currency", field="currency"),
            add(
                "tile",
                "donut_by_currency",
                kind="donut",
                title="Rows by currency",
                measure="rows",
                dimension="by_currency",
            ),
        ),
        "add a pie chart of revenue by region": patch(
            add(
                "tile",
                "pie_by_category",
                kind="pie",
                title="Total amount by region",
                measure="total",
                dimension="by_category",
            )
        ),
        "stacked bar of revenue by region and status": patch(
            add("dimension", "by_status", field="status"),
            add(
                "tile",
                "stacked_bar_by_category",
                kind="stacked_bar",
                title="Total amount by region and status",
                measure="total",
                dimension="by_category",
                series="by_status",
            ),
        ),
        "heatmap of average amount by region and status": patch(
            add("dimension", "by_status", field="status"),
            add(
                "tile",
                "heatmap_by_category",
                kind="heatmap",
                title="Average amount by region and status",
                measure="average",
                dimension="by_category",
                series="by_status",
            ),
        ),
        "add a 100% stacked bar of orders by product and region": patch(
            add("dimension", "by_product", field="product"),
            add(
                "tile",
                "stacked_bar_100_by_product",
                kind="stacked_bar_100",
                title="Rows by product and region",
                measure="rows",
                dimension="by_product",
                series="by_category",
            ),
        ),
        "only North": patch(state={"filters": {"pick": ["North"]}}),
        "only north": ask("'north' is not a value in the data exactly", "region: North"),
        "only Nort": ask("'Nort' is not a value in the data exactly", "region: North"),
        "exclude cancelled": patch(
            add("filter", "status", field="status", kind="category"), state=STATUS_KEEP
        ),
        'exclude status "cancelled"': patch(
            add("filter", "status", field="status", kind="category"), state=STATUS_KEEP
        ),
    },
    "hard": {
        # the starter's breakdown column is currency here (two values, as close to four as status)
        "sankey of orders by status and currency": patch(
            add("dimension", "by_status", field="status"),
            add(
                "tile",
                "sankey_by_status",
                kind="sankey",
                title="Rows by status and currency",
                measure="rows",
                dimension="by_status",
                series="by_category",
            ),
        ),
        "add a donut chart of orders by currency": patch(
            add(
                "tile",
                "donut_by_category",
                kind="donut",
                title="Rows by currency",
                measure="rows",
                dimension="by_category",
            )
        ),
        "add a pie chart of revenue by region": none("10 different values"),
        "stacked bar of revenue by region and status": patch(
            add("dimension", "by_region", field="region"),
            add("dimension", "by_status", field="status"),
            add(
                "tile",
                "stacked_bar_by_region",
                kind="stacked_bar",
                title="Total amount by region and status",
                measure="total",
                dimension="by_region",
                series="by_status",
            ),
        ),
        "heatmap of average amount by region and status": patch(
            add("dimension", "by_region", field="region"),
            add("dimension", "by_status", field="status"),
            add(
                "tile",
                "heatmap_by_region",
                kind="heatmap",
                title="Average amount by region and status",
                measure="average",
                dimension="by_region",
                series="by_status",
            ),
        ),
        "add a 100% stacked bar of orders by product and region": none("10 different values"),
        "only North": patch(
            add("filter", "region", field="region", kind="category"),
            state={"filters": {"region": ["North"]}},
        ),
        "only north": patch(
            add("filter", "region", field="region", kind="category"),
            state={"filters": {"region": ["north"]}},
        ),
        "only Nort": ask(
            "'Nort' is not a value in the data exactly",
            "region: North",
            "region: Nrth",
            "region: north",
        ),
        "exclude cancelled": ask(
            "How is a cancelled order marked in this data?",
            'status = "cancelled"',
            "a negative amount",
        ),
        'exclude status "cancelled"': patch(
            add("filter", "status", field="status", kind="category"),
            state={"filters": {"status": ["completed", "Unknown"]}},
        ),
    },
}


# Studio v2, Week 15: requests made on a dashboard of the linked benchmark (sales, with customers_unique and products
# linked: the fields of a linked table are written table.column). Replayed by tests/studio/test_studio_linked_ask.py.
SEGMENT = "customers_unique.segment"
CATEGORY = "products.category"
BY_SEGMENT = [
    add("dimension", "by_segment", field=SEGMENT),
    add(
        "tile",
        "total_by_segment",
        kind="bar",
        title="Total amount by customer segment",
        measure="total",
        dimension="by_segment",
    ),
]
LINKED = {
    "only Consumer": patch(
        add("filter", "customers_unique_segment", field=SEGMENT, kind="category"),
        state={"filters": {"customers_unique_segment": ["Consumer"]}},
    ),
    'only customers_unique.segment "Consumer"': patch(
        add("filter", "customers_unique_segment", field=SEGMENT, kind="category"),
        state={"filters": {"customers_unique_segment": ["Consumer"]}},
    ),
    'exclude customers_unique.segment "Consumer"': patch(
        add("filter", "customers_unique_segment", field=SEGMENT, kind="category"),
        state={"filters": {"customers_unique_segment": ["Corporate", "Small Business", "Unknown"]}},
    ),
    "only Books": patch(
        add("filter", "products_category", field=CATEGORY, kind="category"),
        state={"filters": {"products_category": ["Books"]}},
    ),
    "exclude Consumer": patch(
        add("filter", "customers_unique_segment", field=SEGMENT, kind="category"),
        state={"filters": {"customers_unique_segment": ["Corporate", "Small Business", "Unknown"]}},
    ),
    "add a filter for customer segment": patch(
        add("filter", "customers_unique_segment", field=SEGMENT, kind="category"),
    ),
    "add a filter for category": patch(
        add("filter", "products_category", field=CATEGORY, kind="category"),
    ),
    "rank customer segment by total": patch(
        add("dimension", "by_customers_unique_segment", field=SEGMENT),
        add("measure", "total_rank", op="rank", of="total", ties="skip"),
        add(
            "tile",
            "total_rank_table",
            kind="table",
            title="Rank by amount",
            measures=["total", "total_rank"],
            dimension="by_customers_unique_segment",
        ),
    ),
    "make a pie chart of total by customer segment": patch(
        add("dimension", "by_customers_unique_segment", field=SEGMENT),
        add(
            "tile",
            "pie_by_customers_unique_segment",
            kind="pie",
            title="Total amount by customers_unique.segment",
            dimension="by_customers_unique_segment",
            measure="total",
        ),
    ),
    # a plain bar chart is the model's: it is told that table.column is a linked field, for a dimension or filter only
    "show total amount by customer segment": patch(*BY_SEGMENT, model=calls(*BY_SEGMENT)),
}

# Two linked tables with a column of the same name: the question names the tables, then the request is asked again.
LINKED_TWO = {
    "rank segment by total": ask(
        "'segment' is a column of more than one table",
        "customers_unique.segment",
        "customers_alt.segment",
    ),
    "rank customers_alt.segment by total": patch(
        add("dimension", "by_customers_alt_segment", field="customers_alt.segment"),
        add("measure", "total_rank", op="rank", of="total", ties="skip"),
        add(
            "tile",
            "total_rank_table",
            kind="table",
            title="Rank by amount",
            measures=["total", "total_rank"],
            dimension="by_customers_alt_segment",
        ),
    ),
}
