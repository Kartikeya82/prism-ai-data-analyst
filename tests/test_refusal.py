"""Questions Prism cannot answer are refused by rule, before any model is called."""

import pytest

from orchestration.refusal import refusal
from tests.test_orchestration import ask, model, session  # noqa: F401 (fixtures)

COLUMNS = ["date", "region", "revenue", "quantity"]


@pytest.mark.parametrize(
    "question, kind",
    [
        ("why did sales drop in March?", "causes"),
        ("Why is revenue lower in the north?", "causes"),
        ("what caused the fall in revenue", "causes"),
        ("what is the cause of the drop", "causes"),
        ("what if we raise prices by 10%", "what-if"),
        ("what would happen if revenue doubled", "what-if"),
        ("forecast revenue", "Forecasting"),
        ("forecast sales for next quarter", "Forecasting"),
        ("what will next quarter look like?", "Forecasting"),
        ("predict revenue for the next 6 months", "Forecasting"),
        ("what will revenue be next year", "Forecasting"),
    ],
)
def test_refused(question, kind):
    assert kind in refusal(question, COLUMNS)


@pytest.mark.parametrize(
    "question",
    [
        "why did you use that method?",
        "why did you use Spearman?",
        "why did u use that methd",
        "predict revenue",
        "predict whether an order will be returned",
        "what factors affect revenue",
        "what drives revenue",
        "total revenue by region",
        "how many orders used next day delivery",
        "show the correlation matrix",
        "explain the best model",
    ],
)
def test_not_refused(question):
    assert refusal(question, COLUMNS) is None


def test_a_column_name_is_not_a_request():
    assert refusal("total forecast_next_month by region", ["region", "forecast_next_month"]) is None
    assert refusal("average forecast by region", ["region", "forecast"]) is None


def test_the_api_refuses_without_calling_a_model(model, session):
    reply = ask(session, "forecast revenue for next month")
    assert reply.status_code == 422 and "not available yet" in reply.json()["detail"]
    assert model.calls == []
