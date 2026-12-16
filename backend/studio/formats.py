"""One formatter for numbers, shared by the tiles and (from Week 6) the exports.

A missing value is "n/a", never a blank and never infinity. A percent is a fraction: 0.153 is 15.3%.
"""

import math

from backend.studio.spec import Format

SYMBOLS = {"USD": "$", "EUR": "€", "GBP": "£", "INR": "₹", "JPY": "¥"}
NOT_AVAILABLE = "n/a"


def _fixed(value: float, places: int) -> str:
    return f"{value:,.{places}f}"


def format_value(value: float | int | None, fmt: Format) -> str:
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return NOT_AVAILABLE
    if fmt.kind == "currency":
        symbol = SYMBOLS.get(fmt.currency or "", (fmt.currency or "") + " ")
        places = 2 if fmt.places is None else fmt.places
        sign = "-" if value < 0 else ""
        return f"{sign}{symbol}{_fixed(abs(value), places)}"
    if fmt.kind == "percent":
        return _fixed(value * 100, 1 if fmt.places is None else fmt.places) + "%"
    if fmt.kind == "integer":
        return _fixed(value, 0)
    if fmt.kind == "decimals":
        return _fixed(value, 2 if fmt.places is None else fmt.places)
    if fmt.kind == "units":
        return f"{_fixed(value, 0 if fmt.places is None else fmt.places)} {fmt.unit}"
    if fmt.places is not None:
        return _fixed(value, fmt.places)
    return _fixed(value, 0) if float(value).is_integer() else _fixed(value, 2)
