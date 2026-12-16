"""Asking about the method in everyday wording ("u" for "you") is answered from the last answer."""

import pytest

from orchestration.response.why import asks_why

COLUMNS = ["revenue", "region", "units_sold"]


@pytest.mark.parametrize(
    "question",
    [
        "explain the query u used with explainable ai",
        "explain the query you used",
        "why did u use that method",
        "which method did u pick",
        "how come u chose spearman",
    ],
)
def test_a_question_about_the_method_used_is_answered_from_the_last_answer(question):
    assert asks_why(question, COLUMNS)


@pytest.mark.parametrize(
    "question",
    [
        "explain the revenue by region",
        "explain why revenue dropped",
        "what is the average of units_sold",
        "show total revenue by region",
    ],
)
def test_a_question_about_the_data_is_not(question):
    assert not asks_why(question, COLUMNS)
