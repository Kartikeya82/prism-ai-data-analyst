"""Plain-English requests that crashed or resolved wrongly (review of Studio Weeks 10-12), asked of the
starter dashboard of both benchmark datasets. All are answered by rule; no model is called."""

import pytest

from tests.studio.helpers import BASE


@pytest.fixture
def starter(studio, monkeypatch):
    from orchestration import studio_tools

    def no_model(*_, **__):
        raise AssertionError("this request should be answered by rule")

    monkeypatch.setattr(studio_tools, "propose", no_model)
    made = studio["client"].post(f"{BASE}/dashboards", json={"dataset_id": studio["dataset_id"]})
    return {**studio, "id": made.json()["id"], "spec": made.json()["spec"]}


def ask(starter, request: str) -> dict:
    got = starter["client"].post(
        f"{BASE}/dashboards/{starter['id']}/ask", json={"request": request}
    )
    assert got.status_code == 200, got.text
    return got.json()


def added(answer: dict, kind: str) -> list[dict]:
    return [op["value"] for op in answer["patch"] if op["op"] == "add" and op["kind"] == kind]


@pytest.mark.parametrize(
    "request_, op",
    [
        ("year-to-date quantity", "ytd"),
        ("share of quantity by status", "percent_of_total"),
        ("cumulative quantity by quarter", "running_total"),
        ("rank status by quantity dense", "rank"),
        ("compare quantity to the previous period by month", "previous_period"),
    ],
)
def test_a_calculation_of_a_column_with_no_measure_yet_is_proposed(starter, request_, op):
    """The rule added a measure for the column and then looked it up in the spec, which did not have it
    yet: the request ended in a server error (StopIteration inside the request)."""
    answer = ask(starter, request_)
    assert answer["kind"] == "patch", answer
    measures = added(answer, "measure")
    assert {"op": "sum", "field": "quantity"} in measures
    assert any(m["op"] == op for m in measures)


@pytest.mark.parametrize("request_", ["rank products by average amount", "yoy of average amount"])
def test_average_in_a_calculation_request_is_not_read_as_a_sum(starter, request_):
    answer = ask(starter, request_)
    assert answer["kind"] == "patch", answer
    measures = {m["id"]: m for m in starter["spec"]["measures"]}
    measures |= {op["id"]: op["value"] for op in answer["patch"] if op["kind"] == "measure"}
    calc = next(m for m in measures.values() if m["op"] in ("rank", "yoy"))
    assert measures[calc["of"]]["op"] == "average"
    assert measures[calc["of"]]["field"] == "amount"


def test_capital_letters_do_not_stop_a_rank_request(starter):
    answer = ask(starter, "Rank Products By Amount")
    assert answer["kind"] == "patch", answer
    tile = added(answer, "tile")[0]
    dims = {d["id"]: d for d in starter["spec"]["dimensions"]}
    dims |= {op["id"]: op["value"] for op in answer["patch"] if op["kind"] == "dimension"}
    assert dims[tile["dimension"]]["field"] == "product"


@pytest.mark.parametrize(
    "request_, said",
    [
        ("histogram of region", "'region' cannot be used here: it is not a number column."),
        (
            "share of amount by order_date",
            "'order_date' cannot be used here: it is not a category column.",
        ),
    ],
)
def test_a_column_of_the_wrong_type_is_not_called_missing(starter, request_, said):
    answer = ask(starter, request_)
    assert answer == {"kind": "none", "message": said}


def test_a_funnel_stage_keeps_the_spelling_typed_when_it_is_a_value(starter):
    """On the hard data 'North' and 'north' are both values; 'north' was read as 'North'."""
    values = set(starter["frame"]["region"].dropna())
    answer = ask(starter, "funnel of orders by region with stages North, north")
    if "north" in values:
        assert answer["kind"] == "patch", answer
        assert added(answer, "tile")[0]["stages"] == ["North", "north"]
    else:  # the clean data has only 'North', so both words are that one stage
        assert "lists the stage 'North' twice" in answer["message"]
