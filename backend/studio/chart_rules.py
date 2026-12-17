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
from backend.studio.ambiguity import Ask, Say, candidates, no_column, norm

KINDS = (  # what a person says -> the tile kind; longer phrases first
    ("small multiples", "small_multiples"),
    ("small multiple", "small_multiples"),
    ("waterfall", "waterfall"),
    ("funnel", "funnel"),
    ("tree map", "treemap"),
    ("treemap", "treemap"),
    ("gauge", "gauge"),
    ("box plot", "box_plot"),
    ("boxplot", "box_plot"),
    ("bullet", "bullet"),
    ("sankey", "sankey"),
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
TWO_WAY = (
    "stacked_bar",
    "stacked_bar_100",
    "stacked_area",
    "matrix",
    "heatmap",
    "small_multiples",
    "sankey",
)
ADVANCED = ("waterfall", "funnel", "gauge", "bullet", "box_plot")  # parsed in their own way
NUMBER = r"-?\d[\d,]*(?:\.\d+)?\s*(?:k|m|thousand|million)?"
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
        return Say(no_column(phrase, self.profile["columns"], types))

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
    if kind in ADVANCED:
        return advanced(kind, rest, text, plan, spec, profile)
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
    wanted = _split(found["d"], "and|split by|then by|for each|by")
    if len(wanted) > 1 and kind not in TWO_WAY:
        return Say(
            f"A {kind.replace('_', ' ')} has one dimension, so it cannot be split by '{wanted[1]}' too."
        )
    if len(wanted) < 2 and kind in TWO_WAY:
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
    if len(dims) == 2 and kind in ("small_multiples", "sankey"):
        n = _distinct(profile, dims[1]["field"])
        if n and not dims[1].get("grain") and n > 12:
            what = "panels" if kind == "small_multiples" else "groups on the right"
            return Say(
                f"'{dims[1]['field']}' has {n} different values, and a {kind.replace('_', ' ')} shows at "
                f"most 12 {what}. Split by a column with fewer values."
            )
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


# --- the Week 12 charts: waterfall, funnel, gauge, bullet and box plot read their own words --------------------


def _amount(text: str) -> float | None:
    """A number as a person writes it: 1,000,000 or 50k or 2 million. None if it is not one."""
    if not re.fullmatch(NUMBER, text.strip(), re.I):
        return None
    word = re.sub(r"[\d,.\-\s]", "", text.lower())
    scale = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6}.get(word, 1)
    return float(re.sub(r"[^\d.\-]", "", text)) * scale


def _target(plan: _Plan, phrase: str, text: str):
    """(a fixed number, or the measure that is the target) for the end of a gauge or bullet request."""
    number = _amount(phrase)
    if number is not None:
        return number, None
    m = plan.measure(phrase)
    return (None, m) if isinstance(m, dict) else _again(m, text, phrase)


def _additive(measure: dict) -> bool:
    return measure.get("op") in ("sum", "count")


def advanced(kind: str, rest: str, text: str, plan: _Plan, spec: dict, profile: dict):
    start = r"^(?:of|for|showing|with)\s+"
    by = r"(?:by|per|across|for each)"
    if kind == "box_plot":
        found = re.match(rf"{start}(?P<f>.+?)\s+{by}\s+(?P<d>.+)$", rest, re.I)
        if not found:
            return None
        column = plan.column(found["f"], ("numeric",))
        if not isinstance(column, str):
            return _again(column, text, found["f"])
        d = plan.dimension(found["d"])
        if not isinstance(d, dict):
            return _again(d, text, found["d"])
        n = _distinct(profile, d["field"])
        if n and not d.get("grain") and n > 12:
            return Say(
                f"'{d['field']}' has {n} different values, and a box plot shows at most 12 boxes. "
                "Filter to fewer, or group by a column with fewer values."
            )
        tile = {
            "kind": kind,
            "field": column,
            "dimension": d["id"],
            "title": f"Spread of {column} by {d.get('grain') or d['field']}",
        }
        return _finish(plan, spec, kind, tile, column)
    if kind == "waterfall":
        years = (
            r"\s*,?\s*(?:from|between|in)?\s*(?P<a>\d{4})\s+(?:to|and|vs\.?|versus|against)"
            r"\s+(?P<b>\d{4})\s*$"
        )
        found = re.match(rf"{start}(?P<m>.+?)\s+{by}\s+(?P<d>.+?){years}", rest, re.I)
        if not found:
            return Say(
                "A waterfall compares two periods, for example "
                "'waterfall of revenue by region from 2025 to 2026'."
            )
        m = plan.measure(found["m"])
        if not isinstance(m, dict):
            return _again(m, text, found["m"])
        if not _additive(m):
            return Say(
                "A waterfall adds up one step for each group, so its measure must be a total or a count."
            )
        d = plan.dimension(found["d"])
        if not isinstance(d, dict):
            return _again(d, text, found["d"])
        if d.get("grain"):
            return Say("A waterfall breaks the change down by a category, not by a date.")
        n = _distinct(profile, d["field"])
        if n and n > 30:
            return Say(
                f"'{d['field']}' has {n} different values, and a waterfall shows at most 30 steps. "
                "Break it down by a column with fewer values."
            )
        a, b = found["a"], found["b"]
        if a == b:
            return Say("A waterfall compares two different periods.")
        periods = [{"label": y, "start": f"{y}-01-01", "end": f"{y}-12-31"} for y in (a, b)]
        tile = {
            "kind": kind,
            "measure": m["id"],
            "dimension": d["id"],
            "periods": periods,
            "title": f"Change in {_label(m)} by {d['field']}, {a} to {b}",
        }
        return _finish(plan, spec, kind, tile, m["id"])
    if kind == "funnel":
        sep = r"(?:\s*:\s*|\s*,\s*|\s+with\s+stages?\s+|\s+stages?\s+|\s+in\s+(?:the\s+)?order\s+|\s+from\s+)"
        found = re.match(rf"{start}(?P<m>.+?)\s+{by}\s+(?P<d>.+?){sep}(?P<s>.+)$", rest, re.I)
        if not found:
            return Say(
                "A funnel needs its stages in order, for example "
                "'funnel of orders by status with stages placed, shipped, delivered'."
            )
        m = plan.measure(found["m"])
        if not isinstance(m, dict):
            return _again(m, text, found["m"])
        d = plan.dimension(found["d"])
        if not isinstance(d, dict):
            return _again(d, text, found["d"])
        if d.get("grain"):
            return Say("A funnel's stages are the values of a category, not dates.")
        wanted = [
            s.strip()
            for s in re.split(r"\s*(?:,|>|->|\bthen\b|\band\b)\s*", found["s"])
            if s.strip()
        ]
        known = next((c.get("values") for c in profile["columns"] if c["name"] == d["field"]), None)
        stages = []
        for word in wanted:
            if known:
                same = [v for v in known if v.lower() == word.lower()]
                hit = word if word in same else next(iter(same), None)
                if hit is None:
                    return Say(
                        f"'{word}' is not a value of '{d['field']}'. Its values include "
                        + ", ".join(f"'{v}'" for v in known[:8])
                        + "."
                    )
                word = hit
            stages.append(word)
        tile = {
            "kind": kind,
            "measure": m["id"],
            "dimension": d["id"],
            "stages": stages,
            "title": f"{_label(m)} by stage of {d['field']}",
        }
        return _finish(plan, spec, kind, tile, d["id"])
    # gauge and bullet: a measure against a target (a number, or another measure)
    goal = r"(?:against|vs\.?|versus|with an? target of|with target|target of|target)"
    if kind == "gauge":
        found = re.match(rf"{start}(?P<m>.+?)\s+{goal}\s+(?P<t>.+)$", rest, re.I)
    else:
        found = re.match(
            rf"{start}(?P<m>.+?)\s+{goal}\s+(?P<t>.+?)\s+{by}\s+(?P<d>.+)$", rest, re.I
        )
    if not found:
        return Say(
            "A gauge needs a target, for example 'gauge of revenue against 1000000' or "
            "'gauge of revenue against orders'."
            if kind == "gauge"
            else "A bullet chart needs a target and groups, for example "
            "'bullet chart of revenue against 50000 by region'."
        )
    m = plan.measure(found["m"])
    if not isinstance(m, dict):
        return _again(m, text, found["m"])
    got = _target(plan, found["t"], text)
    if not isinstance(got, tuple):
        return got
    number, other = got
    tile = {"kind": kind, "title": f"{_label(m)} against its target"}
    if number is not None:
        if number <= 0:
            return Say("A target must be above zero.")
        tile.update(measure=m["id"], target=number)
    else:
        if other["id"] == m["id"]:
            return Say("A target must be a different measure from the one it is compared with.")
        tile["measures"] = [m["id"], other["id"]]
    if kind == "bullet":
        d = plan.dimension(found["d"])
        if not isinstance(d, dict):
            return _again(d, text, found["d"])
        tile.update(
            dimension=d["id"], title=f"{_label(m)} against target by {d.get('grain') or d['field']}"
        )
    return _finish(plan, spec, kind, tile, m["id"])
