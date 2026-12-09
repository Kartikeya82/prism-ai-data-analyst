"""The figures worked out in code for share and difference questions, and the check that a model-written
finding only uses numbers the result (or those figures) states."""

import pytest

from orchestration import graph
from orchestration.response import findings

COLUMNS = ["region", "total_revenue"]
ROWS = [["West", 2221886.4], ["North", 1823811.8], ["East", 1793000.0], ["South", 1294000.0]]


def derived(rows=ROWS, columns=COLUMNS, count=None):
    return findings.derived_figures(columns, rows, len(rows) if count is None else count)


def test_derived_gives_total_shares_and_gap():
    got = derived()
    total = sum(r[1] for r in ROWS)
    assert got["total"] == round(total, 2)
    assert got["share_percent"]["West"] == round(100 * 2221886.4 / total, 2)
    assert sum(got["share_percent"].values()) == pytest.approx(100, abs=0.05)
    assert got["gap"]["between"] == ["West", "North"]
    assert got["gap"]["amount"] == round(2221886.4 - 1823811.8, 2)
    assert got["gap"]["percent_of_second"] == round(100 * (2221886.4 - 1823811.8) / 1823811.8, 2)


@pytest.mark.parametrize(
    "rows, columns, count",
    [
        ([], COLUMNS, 0),
        (ROWS, COLUMNS, 99),  # not the complete result
        ([[f"g{i}", i] for i in range(21)], COLUMNS, 21),  # too many rows
        ([[1, 2.0], [2, 3.0]], COLUMNS, 2),  # no label column
        (ROWS, ["region"], 4),  # no measure column
        ([["a", 40.0], ["b", 60.0]], ["region", "share_pct"], 2),  # already a share
    ],
)
def test_derived_is_empty_when_it_should_not_apply(rows, columns, count):
    assert findings.derived_figures(columns, rows, count) is None


@pytest.mark.parametrize("name", ["avg_amount", "mean_price", "median_revenue", "max_qty"])
def test_derived_gives_no_total_or_shares_for_a_measure_that_does_not_add_up(name):
    assert findings.derived_figures(["region", name], [["a", 500.0], ["b", 501.0]], 2) is None


def test_derived_skips_shares_with_negative_values():
    got = derived([["a", 10.0], ["b", -4.0]])
    assert "share_percent" not in got and got["gap"]["amount"] == 14.0


def supported(text, question="explain the difference between regions", rows=ROWS):
    return findings.numbers_supported(text, COLUMNS, rows, derived(rows), question, [len(rows)])


@pytest.mark.parametrize(
    "text",
    [
        "West is about 2,221,886 and North 1,823,812.",
        "The gap is 398,074.6.",
        "West earns about 2.2 million.",
        "West holds about 31% of the total.",
        "There are 4 regions.",
    ],
)
def test_numbers_that_are_in_the_result_pass(text):
    assert supported(text)


@pytest.mark.parametrize(
    "text",
    [
        "North is 182,3811.",  # a misprinted thousands comma
        "West earns about 5 million.",
        "West is 2,222,000.",
        "The gap is 400,000.",
    ],
)
def test_numbers_that_are_not_in_the_result_fail(text):
    assert not supported(text)


def test_a_number_the_question_gives_passes():
    assert supported("The top 7 are shown.", question="show the top 7")


class Writer:
    """Stands in for the model: gives each wording in turn."""

    def __init__(self, *texts):
        self.texts = list(texts)
        self.calls = 0

    def __call__(self, messages, tools, tier):
        self.calls += 1
        return {"content": self.texts.pop(0), "tool_calls": []}


RESULTS = {"columns": COLUMNS, "rows": ROWS, "row_count": 4}
METHOD = {"tool": "run_sql_query"}


@pytest.fixture
def write(monkeypatch):
    def use(*texts):
        writer = Writer(*texts)
        monkeypatch.setattr(graph, "complete", writer)
        return writer

    return use


def test_a_wrong_number_is_asked_for_again_and_the_correction_is_used(write):
    writer = write("North is 182,3811.", "North is about 1,823,812.")
    text, by_model = graph._finding("explain the difference", METHOD, RESULTS)
    assert (text, by_model) == ("North is about 1,823,812.", True)
    assert writer.calls == 2


def test_a_wrong_number_twice_gives_the_fallback(write):
    writer = write("North is 182,3811.", "North is 5 million.")
    text, by_model = graph._finding("explain the difference", METHOD, RESULTS)
    assert by_model is False
    assert text.startswith("The result has 4 rows; see the table.")
    assert "not in the result" in text
    assert writer.calls == 2


def test_good_wording_is_taken_first_time(write):
    writer = write("West leads with about 31%.")
    assert graph._finding("share of revenue", METHOD, RESULTS) == (
        "West leads with about 31%.",
        True,
    )
    assert writer.calls == 1
