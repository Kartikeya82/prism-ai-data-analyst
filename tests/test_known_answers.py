"""The known-answer set, replayed: rules, tools, SQL and checks run for real, and only the model's
choice of tool is read from benchmarks/plans.json. A question the last live run got right must still
be right; one it got wrong is a model mistake, listed in benchmarks/accuracy.json."""

import json

import pytest

from benchmarks import answers
from benchmarks.questions import questions

pytestmark = pytest.mark.answers


def test_the_set_is_about_a_hundred_questions_with_distinct_ids():
    found = questions()
    assert len(found) >= 90
    assert len({q["id"] for q in found}) == len({q["question"] for q in found}) == len(found)


def test_rows_match_ignores_order_and_extra_columns_but_not_values():
    assert answers.rows_match([["b", 2.0, 9], ["a", 1.0, 9]], [["a", 1], ["b", 2]])
    assert not answers.rows_match([["a", 1.0], ["b", 3.0]], [["a", 1], ["b", 2]])
    assert not answers.rows_match([["a", 1.0]], [["a", 1], ["b", 2]])


def test_everything_the_live_run_got_right_is_still_right():
    live = json.loads(answers.LAST_LIVE.read_text())
    wrong_then = {r["id"] for r in live["wrong"]}
    out = answers.run(say=lambda line: print(line))
    wrong_now = {r["id"] for r in out["results"] if not (r["tool_right"] and r["answer_right"])}
    print(out["summary"])
    assert wrong_now <= wrong_then, sorted(wrong_now - wrong_then)
