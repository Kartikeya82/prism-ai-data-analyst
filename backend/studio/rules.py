"""The common edits, understood by rule with no model call: change a tile's chart type, add or remove
a filter, rename or remove a tile, change the date grain, show the top N, keep or leave out a value,
and "this year" or "last year" on a named date.

`handle` returns an Edit (a patch and perhaps filter values to set), an Ask (the request is
ambiguous), a Say (it cannot be done, and why) or None (not a rule's to answer: the model may be).
"""

import re
from dataclasses import dataclass, field
from datetime import date

from backend.studio import chart_rules
from backend.studio.ambiguity import Ask, Say, candidates, named_in, near, norm

__all__ = ["Ask", "Edit", "Say", "handle"]

TOPS = (5, 10, 20)
LEAD = r"(?:show|keep|only|limit|display|list|just|give|see|filter|use)"


@dataclass
class Edit:
    ops: list[dict]
    state: dict = field(default_factory=dict)  # {"filters": {filter id: value}}
    source: str = "rules"


def _s(pattern: str, text: str):
    return re.search(pattern, text, re.I)


def _m(pattern: str, text: str):
    return re.match(pattern, text, re.I)


def _quoted(text: str) -> str | None:
    found = _s(r"[\"“']([^\"”']+)[\"”']", text)
    return found.group(1).strip() if found else None


# --- finding what a phrase refers to ----------------------------------------------------------------


def _tile(phrase: str, spec: dict, ask: str) -> dict | Ask | None:
    """The tile a phrase names: by quoted title or id, by title, by kind ("the bar chart"), or the only
    tile it could be. `ask` is the request with {tile} where the choice goes."""
    tiles = spec["tiles"]
    word = norm(_quoted(phrase) or phrase)
    for t in tiles:
        if word in (norm(t["id"]), norm(t.get("title", ""))):
            return t
    hits = [t for t in tiles if norm(t.get("title", "")) and norm(t["title"]) in word]
    if not hits:
        kind = next(
            (k for k in ("bar", "line", "table", "pie", "donut", "area") if _s(rf"\b{k}\b", word)),
            None,
        )
        hits = [t for t in tiles if kind and t["kind"] == kind]
    if not hits and _s(r"\b(kpi|number|total)\b", word):
        hits = [t for t in tiles if t["kind"] == "kpi"]
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1:
        return Ask(
            "Which tile?",
            [
                (t.get("title") or t["id"], ask.format(tile=f'"{t.get("title") or t["id"]}"'))
                for t in hits
            ],
        )
    return None


def _column(phrase: str, profile: dict, ask: str, types=None) -> str | Ask | Say:
    found = candidates(phrase, profile["columns"], types)
    if len(found) == 1:
        return found[0]
    if found:
        return Ask(
            f"Which column do you mean by '{phrase}'?", [(n, ask.format(field=n)) for n in found]
        )
    return Say(f"The data has no column that matches '{phrase}'.")


def _filter_for(spec: dict, name: str, profile: dict) -> tuple[str, list[dict]]:
    """The id of the filter on a column, and the operation that adds it if there is none."""
    have = next((f for f in spec["filters"] if f["field"] == name), None)
    if have:
        return have["id"], []
    kind = next(c["type"] for c in profile["columns"] if c["name"] == name)
    return name, [
        {
            "op": "add",
            "kind": "filter",
            "id": name,
            "value": {"field": name, "kind": "date" if kind == "datetime" else "category"},
        }
    ]


# --- the rules --------------------------------------------------------------------------------------


def _chart_type(text, spec, profile):
    m = _s(
        r"\b(?:make|change|turn|switch|convert|show|display)\s+(?P<t>.+?)\s+(?:(?:to|into|as)\s+(?:an?\s+)?|an?\s+)(?P<k>bar|line|table|pie|donut|area)(?:\s+(?:chart|graph|view))?\s*$",
        text,
    )
    if not m:
        return None
    tile = _tile(m["t"], spec, f"make {{tile}} a {m['k']} chart")
    if not isinstance(tile, dict):
        return tile
    if tile["kind"] == "kpi":
        return Say("A number tile has no chart type to change.")
    if tile["kind"] == m["k"].lower():
        return Say(f"'{tile.get('title') or tile['id']}' is already a {m['k']}.")
    value = {"kind": m["k"].lower()}
    if m["k"].lower() == "table":
        value.update(measure=None, measures=[tile["measure"]]) if tile.get("measure") else None
    elif tile.get("measures"):
        value.update(measure=tile["measures"][0], measures=[])
    return Edit([{"op": "change", "kind": "tile", "id": tile["id"], "value": value}])


def _add_chart(text, spec, profile):
    """A new pie, stacked bar, area, combo, matrix, heatmap, scatter or histogram (chart_rules.py)."""
    got = chart_rules.add_chart(text, spec, profile)
    return Edit(got) if isinstance(got, list) else got


def _add_filter(text, spec, profile):
    m = _s(
        r"\b(?:add|create|put|make)\s+(?:me\s+)?(?:a\s+|an\s+)?(?:new\s+)?filter\s+(?:for|on|by|of)\s+(?P<f>.+?)\s*$",
        text,
    ) or _m(r"^filter\s+(?:by|on)\s+(?P<f>.+?)\s*$", text)
    if not m:
        return None
    name = _column(m["f"], profile, "add a filter on {field}")
    if not isinstance(name, str):
        return name
    if any(f["field"] == name for f in spec["filters"]):
        return Say(f"There is already a filter on '{name}'.")
    _, ops = _filter_for(spec, name, profile)
    return Edit(ops)


def _remove_filter(text, spec, profile):
    m = _s(
        r"\b(?:remove|delete|drop|get rid of)\s+(?:the\s+)?(?:filter\s+(?:for|on|by)\s+(?P<a>.+?)|(?P<b>.+?)\s+filter)\s*$",
        text,
    )
    if not m:
        return None
    phrase = m["a"] or m["b"]
    found = [
        f
        for f in spec["filters"]
        if norm(f["field"]) == norm(phrase) or norm(f["id"]) == norm(phrase)
    ]
    if not found:
        found = [f for f in spec["filters"] if norm(phrase) in norm(f["field"])]
    if len(found) > 1:
        return Ask(
            "Which filter?", [(f["field"], f"remove the filter on {f['field']}") for f in found]
        )
    if not found:
        return Say(f"The dashboard has no filter on '{phrase}'.")
    return Edit([{"op": "remove", "kind": "filter", "id": found[0]["id"]}])


def _rename(text, spec, profile):
    m = _s(r"\b(?:rename|retitle|call)\s+(?P<t>.+?)\s+(?:to|as)\s+(?P<n>.+?)\s*$", text)
    if not m:
        return None
    name = _quoted(m["n"]) or m["n"].strip(" .")
    tile = _tile(m["t"], spec, f'rename {{tile}} to "{name}"')
    if not isinstance(tile, dict):
        return tile
    return Edit([{"op": "change", "kind": "tile", "id": tile["id"], "value": {"title": name}}])


def _remove_tile(text, spec, profile):
    m = _s(r"\b(?:remove|delete|drop|get rid of)\s+(?:the\s+)?(?P<t>.+?)\s*$", text)
    if not m:
        return None
    tile = _tile(m["t"], spec, "remove {tile}")
    return (
        Edit([{"op": "remove", "kind": "tile", "id": tile["id"]}])
        if isinstance(tile, dict)
        else tile
    )


def _grain(text, spec, profile):
    m = _s(
        r"\b(?:(?:change|set|switch)\s+(?:the\s+)?(?:time\s+)?grain\s+to|group\s+(?:the\s+)?dates?\s+by|(?:show|make)\s+(?:it|this|everything|the\s+dashboard)\s+(?:by|per))\s+(?P<g>year|quarter|month)",
        text,
    )
    if not m:
        return None
    dated = [d for d in spec["dimensions"] if d.get("grain")]
    if not dated:
        return Say("No tile on this dashboard groups by date, so there is no grain to change.")
    ops = [
        {"op": "change", "kind": "dimension", "id": d["id"], "value": {"grain": m["g"].lower()}}
        for d in dated
        if d["grain"] != m["g"].lower()
    ]
    return Edit(ops) if ops else Say(f"Dates are already grouped by {m['g']}.")


def _top(text, spec, profile):
    m = _m(
        rf"^{LEAD}\s+(?:me\s+)?(?:only\s+)?(?:the\s+)?(?:top|first|best|biggest|largest|most)\s*(?P<n>\d+)?\s*(?P<what>.*)$",
        text,
    )
    if not m:
        return None
    what = re.sub(r"\b(?:by|of|in|for|the|tile|chart|table)\b", " ", m["what"]).strip()
    dims = {d["id"]: d for d in spec["dimensions"] if not d.get("grain")}
    wanted = [
        d
        for d in dims.values()
        if what and (norm(d["field"]) in norm(what) or norm(what).rstrip("s") in norm(d["field"]))
    ]
    if not wanted:
        used = {
            t.get("dimension") for t in spec["tiles"] if t["kind"] in ("bar", "table")
        } & dims.keys()
        wanted = [dims[i] for i in used] if len(used) == 1 else []
    if len(wanted) != 1:
        if wanted:
            return Ask(
                "Which breakdown?",
                [(d["field"], f"show top {m['n'] or 5} {d['field']}") for d in wanted],
            )
        return (
            Say("Say which breakdown to limit, for example 'show the top 5 regions'.")
            if m["n"]
            else None
        )
    if not m["n"]:
        return Ask("How many?", [(f"Top {n}", f"show top {n} {wanted[0]['field']}") for n in TOPS])
    return Edit(
        [
            {
                "op": "change",
                "kind": "dimension",
                "id": wanted[0]["id"],
                "value": {"top": int(m["n"]), "sort": "value_desc"},
            }
        ]
    )


# --- values and dates ----------------------------------------------------------------------------------


def _values(profile: dict) -> dict[str, list[str]]:
    """The columns whose values are all known."""
    return {
        c["name"]: c["values"]
        for c in profile["columns"]
        if c.get("values") and c["distinct"] <= len(c["values"])
    }


def _keep(spec, profile, name: str, keep: list[str]) -> Edit:
    filter_id, ops = _filter_for(spec, name, profile)
    return Edit(ops, {"filters": {filter_id: keep}})


def _exact(word: str, profile: dict) -> list[tuple[str, str]]:
    return [(c, word) for c, values in _values(profile).items() if word in values]


def _only_or_exclude(text, spec, profile):
    m = _m(
        r"^(?:(?P<only>only|just|keep only|filter to|show only)|(?P<out>exclude|excluding|without|except|leave out|drop))\s+(?:the\s+)?(?P<v>.+?)\s*$",
        text,
    )
    if not m:
        return None
    word = re.sub(r"\s+(?:orders|rows|region|regions|sales|data|only|please)$", "", m["v"]).strip()
    column = _m(r'^(\w+)\s+"(.+)"$', word)
    if column:  # the exact form the clarifying questions send: only region "North"
        pairs = [(column[1], column[2])] if column[2] in _values(profile).get(column[1], []) else []
    else:
        pairs = _exact(word, profile)
    if not pairs:
        return None
    if len(pairs) > 1:
        verb = "only" if m["only"] else "exclude"
        return Ask(
            f"'{word}' is a value in more than one column. Which?",
            [(c, f'{verb} {c} "{word}"') for c, _ in pairs],
        )
    name, value = pairs[0]
    if m["only"]:
        return _keep(spec, profile, name, [value])
    values = _values(profile)[name]
    missing = next(c["missing"] for c in profile["columns"] if c["name"] == name)
    return _keep(
        spec, profile, name, [v for v in values if v != value] + (["Unknown"] if missing else [])
    )


def _year(text, spec, profile):
    # Only a request that is nothing but the year: anything more (a measure, an exclusion) is not
    # for this rule, which would drop it.
    m = _m(
        r"^(?:(?:show|only|just|keep|use|limit(?:\s+it)?\s+to|filter\s+to|for|data|rows|in|from)\s+)*(?P<w>this|last)\s+year(?:\s+(?:using|on|by)\s+\w+)?\s*$",
        text,
    )
    if not m:
        return None
    dates = [c["name"] for c in profile["columns"] if c["type"] == "datetime"]
    named = named_in(text, dates)
    if not named:
        return None
    year = date.today().year - (1 if m["w"].lower() == "last" else 0)
    filter_id, ops = _filter_for(spec, named[0], profile)
    return Edit(ops, {"filters": {filter_id: {"start": f"{year}-01-01", "end": f"{year}-12-31"}}})


# --- when to ask ----------------------------------------------------------------------------------------


def _ask_first(text: str, spec: dict, profile: dict):
    """Questions that come before anything is done: a word with several meanings, a value that is not
    in the data exactly, a "top" with no number."""
    dates = [c["name"] for c in profile["columns"] if c["type"] == "datetime"]
    if _s(r"\b(?:this|last)\s+year\b", text) and len(dates) > 1 and not named_in(text, dates):
        main = spec.get("main_date")
        return Ask(
            "Which date do you mean?",
            [(d + (" (the main date)" if d == main else ""), f"{text} using {d}") for d in dates],
        )
    gone = _s(
        r"\b(?:excluding|exclude|without|except|not|no)\s+(?:the\s+)?(?P<w>cancel|refund|return)\w*",
        text,
    )
    if gone and not _s(r'\b(?:exclude|excluding)\s+\w+\s+"', text):
        return _marked(text, gone["w"].lower(), profile)
    m = _m(
        r"^(?:only|just|keep only|show only|exclude|excluding|without|except)\s+(?:the\s+)?(?P<v>[\w' -]+?)(?:\s+(?:orders|rows|region|regions|sales|data))?\s*$",
        text,
    )
    if m and not _exact(m["v"], profile) and not _m(r'^\w+\s+"', m["v"]):
        close = [(c, v) for c, vs in _values(profile).items() for v in near(m["v"], vs)]
        verb = "only" if _m(r"^(?:only|just|keep only|show only)", text) else "exclude"
        if close:
            return Ask(
                f"'{m['v']}' is not a value in the data exactly. Did you mean one of these?",
                [(f"{c}: {v}", f'{verb} {c} "{v}"') for c, v in close[:5]],
            )
    return None


def _marked(text, stem, profile):
    """How a cancelled, refunded or returned order is marked in this data, when it can be marked in
    more than one way."""
    found = [(c, v) for c, vs in _values(profile).items() for v in vs if stem in v.lower()]
    negative = [
        c["name"] for c in profile["columns"] if c["type"] == "numeric" and (c.get("min") or 0) < 0
    ]
    if len(found) + len(negative) < 2:
        return None
    choices = [(f'{c} = "{v}"', f'exclude {c} "{v}"') for c, v in found]
    choices += [(f"a negative {n}", f"exclude negative {n}") for n in negative]
    return Ask("How is a cancelled order marked in this data?", choices)


def _negative(text, spec, profile):
    if _m(r"^exclude negative \w+$", text):
        return Say(
            "A filter can keep or leave out values of a text column, not rows by their sign, so negative amounts cannot be left out here. Pick a status column value instead, or clean the data first."
        )
    return None


RULES = (
    _negative,
    _only_or_exclude,
    _year,
    _add_chart,
    _chart_type,
    _add_filter,
    _remove_filter,
    _rename,
    _grain,
    _top,
    _remove_tile,
)


def handle(request: str, spec: dict, profile: dict):
    """A rule's answer to the request, or None."""
    text = request.strip().rstrip(".?!")
    asked = _ask_first(text, spec, profile)
    if asked:
        return asked
    for rule in RULES:
        got = rule(text, spec, profile)
        if got is not None:
            return got
    return None
