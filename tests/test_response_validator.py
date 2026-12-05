import pytest

from orchestration.response.validator import validate_response

VALID = {
    "finding": "West has the highest revenue.",
    "method_citation": "I ran a SQL GROUP BY query using DuckDB directly on your local file.",
    "code": "SELECT region, SUM(revenue) FROM data GROUP BY region",
    "validation": "pass",
}


def test_valid_response_has_no_errors():
    assert validate_response(VALID) == []


@pytest.mark.parametrize("field", list(VALID))
def test_missing_field_is_reported(field):
    response = {k: v for k, v in VALID.items() if k != field}
    assert validate_response(response) == [f"missing or empty: {field}"]


@pytest.mark.parametrize("value", ["", "   ", None, 5])
def test_empty_or_non_text_field_is_reported(value):
    assert validate_response({**VALID, "finding": value}) == ["missing or empty: finding"]


def test_unknown_validation_status_is_reported():
    errors = validate_response({**VALID, "validation": "ok"})
    assert errors == ["validation must be one of: pass, warn, fail"]
