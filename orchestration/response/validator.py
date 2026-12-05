"""The standard response format: finding, method citation, code, validation indicator."""

TEXT_FIELDS = ("finding", "method_citation", "code")
STATUSES = ("pass", "warn", "fail")


def validate_response(response: dict) -> list[str]:
    """Return a list of format errors. An empty list means the response conforms."""
    errors = [
        f"missing or empty: {field}"
        for field in TEXT_FIELDS
        if not isinstance(response.get(field), str) or not response[field].strip()
    ]
    if "validation" not in response:
        errors.append("missing or empty: validation")
    elif response["validation"] not in STATUSES:
        errors.append(f"validation must be one of: {', '.join(STATUSES)}")
    return errors
