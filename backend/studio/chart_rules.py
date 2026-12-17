"""Adding one of the new charts by plain English, by rule with no model call:

    add a pie chart of revenue by region
    stacked bar of revenue by region and status        100% stacked bar, stacked area (same form)
    area chart of orders by month
    combo chart of revenue and orders by region        the first is the bars, the second the line
    matrix of average amount by region and status      heatmap (same form)
    scatter of revenue against units by product
    histogram of amount

`add_chart` returns the operations of a patch, an Ask (a word that could mean more than one column), a
Say (it cannot be done, and why) or None (not a request for a new chart). The measure and the dimensions
are found in the spec first and only added when there is none; nothing is applied until the person confirms.
"""

import re

from backend.studio import starter
from backend.studio.ambiguity import Ask, Say, candidates, norm

KINDS = (  # what a person says -> the tile kind; longer phrases first
    ("100% stacked bar", "stacked_bar_100"),
    ("100 percent stacked bar", "stacked_bar_100"),
    ("stacked bar", "stacked_bar"),
    ("stacked column", "stacked_bar"),
    ("stacked area", "stacked_area"),
    ("scatter plot", "scatter"),
    ("scatter", "scatter"),
    ("histogram", "histogram"),
    ("heatmap", "heatmap"),
    ("heat map", "heatmap"),
    ("matrix", "matrix"),
    ("combo", "combo"),
    ("doughnut", "donut"),
    ("donut", "donut"),
    ("pie", "pie"),
    ("area", "area"),
)
MONEY_WORDS = ("revenue", "sales", "turnover", "income", "money", "takings")
COUNT_WORDS = ("orders", "order", "rows", "records", "count", "number of orders", "transactions")
LEAD = r"(?:(?:please\s+)?(?:add|create|make|show|draw|build|plot|give|put)(?:\s+me)?\s+)?(?:(?:a|an|the|one)\s+)?"
WORDS = {
    "stacked_bar": "stacked bar",
    "stacked_bar_100": "100% stacked bar",
    "stacked_area": "stacked area",
}


def _kind(text: str):
    for phrase, kind in KINDS:
        found = re.match(
            rf"^{LEAD}{re.escape(phrase)}(?:\s+(?:chart|graph|plot|diagram))?\s+(?P<rest>.+)$",
            text,
            re.I,
        )
        if found:
            return kind, found["rest"].strip()
    return None


def _split(rest: str, joiners: str) -> list[str]:
    return [p.strip() for p in re.split(rf"\s+(?:{joiners})\s+", rest, flags=re.I) if p.strip()]


def _unique(base: str, taken: set[str]) -> str:
    name, n = base, 2
    while name in taken:
        name, n = f"{base}_{n}", n + 1
    return name


def _label(measure: dict) -> str:
    field = measure.get("field")
    return {
        "sum": f"Total {field}",
        "average": f"Average {field}",
        "min": f"Lowest {field}",
        "max": f"Highest {field}",
        "distinct_count": f"Different {field}",
        "count": f"Count of {field}" if field else "Rows",
    }.get(measure["op"], measure["id"])


class _Plan:
    """The operations so far, with what the spec already has."""

    def __init__(self, spec: dict, profile: dict):
        self.spec, self.profile, self.ops = spec, profile, []
        self.measures = list(spec["measures"])
        self.dimensions = list(spec["dimensions"])

    def column(self, phrase: str, types) -> str | Ask | Say:
        found = candidates(phrase, self.profile["columns"], types)
        if len(found) == 1:
            return found[0]
        if found:
            return Ask(f"Which column do you mean by '{phrase}'?", [(n, None) for n in found])
        return Say(f"The data has no column that matches '{phrase}'.")

    def measure(self, phrase: str) -> dict | Ask | Say:
        text = norm(phrase)
        for m in self.measures:
            if norm(m["id"]) == text:
                return m
        spoken = re.match(
            r"^(average|avg|mean|sum of|total|sum|highest|max|lowest|min)\s+(?:of\s+)?(.+)$", text
        )
        words = {"average": "average", "avg": "average", "mean": "average", "sum of": "sum", "total": "sum",
                 "sum": "sum", "highest": "max", "max": "max", "lowest": "min", "min": "min"}  # fmt: skip
        if text in COUNT_WORDS or text.startswith("number of "):
            return self._have({"op": "count"}, "rows")
        op, name = (words[spoken[1]], spoken[2]) if spoken else ("sum", text)
        if name in MONEY_WORDS:
            money = starter._number(self.profile["columns"])
            if money is None:
                return Say("The data has no number column to use as revenue.")
            return self._have({"op": op, "field": money}, f"{op}_{money}")
        column = self.column(name, ("numeric",))
        if not isinstance(column, str):
            return column
        return self._have({"op": op, "field": column}, f"{op}_{column}")

    def _have(self, value: dict, base: str) -> dict:
        for m in self.measures:
            if m["op"] == value["op"] and m.get("field") == value.get("field"):
                return m
        measure = {
            "id": _unique(norm(base).replace(" ", "_"), {m["id"] for m in self.measures}),
            **value,
        }
        self.measures.append(measure)
        self.ops.append({"op": "add", "kind": "measure", "id": measure["id"], "value": value})
        return measure

    def dimension(self, phrase: str) -> dict | Ask | Say:
        text = norm(phrase)
        main = self.spec.get("main_date")
        if text in ("month", "quarter", "year", "months", "quarters", "years") and main:
            return self._dimension(main, text.rstrip("s"))
        columns = self.profile["columns"]
        found = candidates(phrase, columns, ("categorical", "boolean", "datetime"))
        if len(found) != 1:
            return self.column(phrase, ("categorical", "boolean", "datetime"))
        kind = next(c["type"] for c in columns if c["name"] == found[0])
        return self._dimension(found[0], "month" if kind == "datetime" else None)

    def _dimension(self, field: str, grain: str | None) -> dict:
        for d in self.dimensions:
            if d["field"] == field and d.get("grain") == grain and not d.get("top"):
                return d
        dimension = {"id": _unique(f"by_{norm(field).replace(' ', '_')}{'_' + grain if grain else ''}", {d['id'] for d in self.dimensions}), "field": field, **({"grain": grain} if grain else {})}  # fmt: skip
        self.dimensions.append(dimension)
        self.ops.append(
            {
                "op": "add",
                "kind": "dimension",
                "id": dimension["id"],
                "value": {k: v for k, v in dimension.items() if k != "id"},
            }
        )
        return dimension


def _distinct(profile: dict, field: str) -> int | None:
    return next((c.get("distinct") for c in profile["columns"] if c["name"] == field), None)


def add_chart(text: str, spec: dict, profile: dict):
    got = _kind(text)
    if got is None:
        return None
    kind, rest = got
    plan = _Plan(spec, profile)
    tile = {"kind": kind}
    if kind == "histogram":
        found = re.match(r"^(?:of|for|showing|with)\s+(?P<f>.+)$", rest, re.I)
        if not found:
            return None
        column = plan.column(found["f"], ("numeric",))
        if not isinstance(column, str):
            return column
        tile.update(field=column, title=f"Distribution of {column}")
        return _finish(plan, spec, kind, tile, "of_" + column)
    found = re.match(
        r"^(?:of|for|showing|with)\s+(?P<m>.+?)\s+(?:by|per|over|across|for each)\s+(?P<d>.+)$",
        rest,
        re.I,
    )
    if not found:
        return None
    if kind == "scatter":
        pair = re.match(
            r"^(?P<x>.+?)\s+(?:against|vs\.?|versus|and)\s+(?P<y>.+)$", found["m"], re.I
        )
        if not pair:
            return Say(
                "A scatter needs two measures, for example 'scatter of revenue against units by product'."
            )
        phrases = [pair["x"], pair["y"]]
    elif kind == "combo":
        phrases = _split(found["m"], "and|with|plus|against")
        if len(phrases) != 2:
            return Say(
                "A combo needs two measures, for example 'combo chart of revenue and orders by region'."
            )
    else:
        phrases = [found["m"]]
    measures = []
    for phrase in phrases:
        m = plan.measure(phrase)
        if not isinstance(m, dict):
            return _again(m, text, phrase)
        measures.append(m)
    wanted = _split(found["d"], "and|split by|then by|by")
    if len(wanted) > 1 and kind not in (
        "stacked_bar",
        "stacked_bar_100",
        "stacked_area",
        "matrix",
        "heatmap",
    ):
        return Say(
            f"A {kind.replace('_', ' ')} has one dimension, so it cannot be split by '{wanted[1]}' too."
        )
    if len(wanted) < 2 and kind in (
        "stacked_bar",
        "stacked_bar_100",
        "stacked_area",
        "matrix",
        "heatmap",
    ):
        return Say(
            f"A {kind.replace('_', ' ')} needs two dimensions, for example 'revenue by region and status'."
        )
    if len(wanted) > 2:
        return Say("A chart can be split by two columns, not more.")
    dims = []
    for phrase in wanted:
        d = plan.dimension(phrase)
        if not isinstance(d, dict):
            return _again(d, text, phrase)
        dims.append(d)
    refusal = _too_many(kind, dims, profile)
    if refusal:
        return refusal
    first = measures[0]
    names = [d.get("grain") or d["field"] for d in dims]  # "month", not the date column's name
    base = f"{_label(first)} by {' and '.join(names)}"
    if kind == "combo":
        base = f"{_label(first)} and {_label(measures[1])} by {names[0]}"
    elif kind == "scatter":
        base = f"{_label(first)} against {_label(measures[1])} by {names[0]}"
    tile.update(title=base, dimension=dims[0]["id"])
    if kind in ("combo", "scatter"):
        tile["measures"] = [m["id"] for m in measures]
    else:
        tile["measure"] = first["id"]
    if len(dims) == 2:
        tile["series"] = dims[1]["id"]
    return _finish(plan, spec, kind, tile, dims[0]["id"])


def _again(problem, text: str, phrase: str):
    """A question whose choices make the ambiguous word exact in the request."""
    if isinstance(problem, Ask):
        return Ask(
            problem.question,
            [
                (label, re.sub(re.escape(phrase), label, text, count=1, flags=re.I))
                for label, _ in problem.choices
            ],
        )
    return problem


def _too_many(kind: str, dims: list[dict], profile: dict):
    limits = {"pie": 8, "donut": 8}
    for d in dims[:1]:
        n = _distinct(profile, d["field"])
        if kind in limits and n and not d.get("grain") and min(n, d.get("top") or n) > limits[kind]:
            return Say(
                f"'{d['field']}' has {n} different values, and a {kind} shows at most {limits[kind]}. "
                f"Show the top {limits[kind]} first, or ask for a bar chart."
            )
    if len(dims) == 2 and kind in ("stacked_bar", "stacked_bar_100", "stacked_area"):
        n = _distinct(profile, dims[1]["field"])
        if n and not dims[1].get("grain") and n > 8:
            return Say(
                f"'{dims[1]['field']}' has {n} different values, and a stack shows at most 8 series. Split by a column with fewer values."
            )
    if len(dims) == 2 and kind in ("matrix", "heatmap"):
        n = _distinct(profile, dims[1]["field"])
        if n and not dims[1].get("grain") and n > 24:
            return Say(
                f"'{dims[1]['field']}' has {n} different values, and a {kind} shows at most 24 columns."
            )
    return None


def _finish(plan: _Plan, spec: dict, kind: str, tile: dict, name: str):
    taken = {t["id"] for t in spec["tiles"]}
    tile_id = _unique(f"{kind}_{name}", taken)
    plan.ops.append({"op": "add", "kind": "tile", "id": tile_id, "value": tile})
    return plan.ops
