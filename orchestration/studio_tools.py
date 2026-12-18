"""The model's tool for editing a Studio dashboard in plain English. The model is given the dashboard's
spec and the data's fields (types and example values) and may call propose_patch. The tool never
changes anything: it only names patch operations. The operations are checked as a patch, applied to a copy of
the spec and checked again by the spec's own rules before a person is shown them (backend/studio/ask.py),
so a made-up field or a malformed call is refused there, not here.

The call goes through `complete()` like every other model call. Answers are kept in memory by the
spec and the request, so asking the same thing twice costs one call.
"""

import hashlib
import json
from collections import OrderedDict

from orchestration.llm.provider import complete

KEPT = 128
_ANSWERS: OrderedDict[str, dict] = OrderedDict()

_VALUE = (
    "add: the whole part. change: only the settings to set. remove: leave out. Settings by kind. "
    "tile: kind (kpi, bar, line, table, stacked_bar, stacked_bar_100, area, stacked_area, combo, pie, donut, "
    "histogram, matrix, heatmap, scatter, waterfall, funnel, treemap, small_multiples, gauge, box_plot, bullet or "
    "sankey), title, measure (a measure id; kpi, bar, line, area, pie, donut, "
    "stacked_bar, stacked_bar_100, stacked_area, matrix, heatmap, waterfall, funnel, treemap, small_multiples, "
    "sankey, and gauge or bullet with a fixed target), measures (measure ids; table, combo: bars then "
    "line, scatter: x then y, gauge or bullet with a target measure: the actual then the target), dimension "
    "(a dimension id; every kind but kpi, gauge and histogram; line, area and "
    "stacked_area need a date dimension), series (a second dimension id; stacked_bar, stacked_bar_100, "
    "stacked_area, matrix, heatmap, small_multiples: one panel for each value, sankey: the right-hand side), "
    "field (a number column; histogram and box_plot), periods (waterfall only: exactly two, each "
    "{label, start, end} with days as YYYY-MM-DD that do not overlap; the dimension must be a category and the "
    "main date is cut into them), stages (funnel only: the values of its dimension, in order, at least two), "
    "target (gauge or bullet: a fixed number above zero, instead of a second measure). A pie or donut shows at most 8 slices "
    "and its measure must be a sum or a count; so must a stacked chart's, a waterfall's, a treemap's and a "
    "sankey's. A waterfall shows at most 30 steps, small multiples and a sankey at most 12 panels or groups, a "
    "box plot at most 12 boxes. A treemap groups what is beyond its 30 largest groups as Other. A box plot, "
    "bullet and sankey are only in Studio, not in the Power BI export. "
    "measure: op (sum, average, min, max, count, distinct_count, ratio, growth, yoy, mom, previous_period, "
    "ytd, percent_of_total, running_total, rank), field (a column; count may "
    "leave it out), numerator and denominator (measure ids, for ratio), of (a measure id: the one that growth, "
    "yoy, mom, previous_period, ytd, percent_of_total, running_total or rank is worked out from; not another "
    "calculation; ytd, running_total and percent_of_total need a sum or count), total (percent_of_total "
    "only, required: all_rows or ignore_dimension), ties (rank only, required: skip or dense). "
    "yoy, mom, previous_period and ytd need a main date, and on a bar, line or table a dimension that groups "
    "it by year, quarter or month. "
    "format ({kind: number, currency, percent, integer, decimals or units}). "
    "dimension: field (a column), grain (year, quarter or month: only for a date column), "
    "sort (value_desc, value_asc, label_asc or label_desc), top (keep the first N groups). "
    "filter: field (a column), kind (category or date)."
)

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "propose_patch",
            "description": "Propose changes to the dashboard as a list of operations. Nothing is applied until "
            "the person confirms. All the changes a request needs go in this one call.",
            "parameters": {
                "type": "object",
                "properties": {
                    "ops": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "op": {"enum": ["add", "change", "remove"]},
                                "kind": {"enum": ["tile", "measure", "dimension", "filter"]},
                                "id": {
                                    "type": "string",
                                    "description": "a short lowercase name, no spaces",
                                },
                                "value": {"type": "object", "description": _VALUE},
                            },
                            "required": ["op", "kind", "id"],
                        },
                    }
                },
                "required": ["ops"],
            },
        },
    }
]


class ToolError(ValueError):
    pass


def to_ops(calls: list[dict]) -> list[dict]:
    """The operations in the model's calls. Anything but propose_patch with a list of operations is an error."""
    ops = []
    for call in calls:
        arguments = call.get("arguments")
        if (
            call["name"] != "propose_patch"
            or not isinstance(arguments, dict)
            or not isinstance(arguments.get("ops"), list)
        ):
            raise ToolError(f"The model asked for something Studio cannot do ({call['name']}).")
        ops += arguments["ops"]
    return ops


_LINKED = (
    "A field written table.column belongs to a linked lookup table. Use it only as the field of a dimension or "
    "a filter (they are text columns), never as the field of a measure. When two linked tables have a column "
    "of that name and the request does not say which table, call nothing and ask which table in one sentence.\n"
)


def _system(spec: dict, fields: list[dict], page: str | None = None) -> str:
    shown = {k: spec[k] for k in ("main_date", "measures", "dimensions", "filters")}
    pages = spec.get("pages") or []
    first = pages[0]["id"] if pages else None
    shown["tiles"] = [
        {
            k: t.get(k)
            for k in ("id", "kind", "title", "measure", "measures", "dimension")
            if t.get(k)
        }
        | ({"page": t.get("page") or first} if len(pages) > 1 else {})
        for t in spec["tiles"]
    ]
    where = (
        f"The person is looking at the page '{page}'. A tile on another page is not on this page, so "
        "if they ask for something that exists only on another page, add it as a new tile; do not say it is already there.\n"
        if page and len(pages) > 1
        else ""
    )
    return (
        "You change a data dashboard by calling propose_patch once, with every change the request needs; "
        "nothing is applied until the person confirms it. Use only the fields listed below, spelled exactly. Prefer measures "
        "and dimensions that already exist. A measure or dimension shows nothing by itself: when a request "
        "needs a new one, add it and also add or change a tile so that a tile uses it, in the same call. Ids are short lowercase names. Leave out any setting that does not "
        "apply (grain is only for date columns). If the request cannot be done "
        "with propose_patch, or a field it needs does not exist, call nothing and answer in one plain sentence.\n"
        f"{where}{_LINKED if spec.get('tables') else ''}\n"
        f"Fields (name, type, examples or range): {json.dumps(fields)}\n\nDashboard: {json.dumps(shown)}"
    )


def propose(request: str, spec: dict, fields: list[dict], page: str | None = None) -> dict:
    """{"ops": [...]} or {"message": sentence}. Raises ToolError for a call that makes no sense."""
    key = hashlib.sha256(
        json.dumps([spec, fields, request, page], sort_keys=True).encode()
    ).hexdigest()
    if key in _ANSWERS:
        _ANSWERS.move_to_end(key)
        return _ANSWERS[key]
    got = complete(
        [
            {"role": "system", "content": _system(spec, fields, page)},
            {"role": "user", "content": request},
        ],
        TOOLS,
        "light",
    )
    calls = got.get("tool_calls") or []
    answer = (
        {"ops": to_ops(calls)}
        if calls
        else {"message": (got.get("content") or "").strip() or "I could not tell what to change."}
    )
    _ANSWERS[key] = answer
    while len(_ANSWERS) > KEPT:
        _ANSWERS.popitem(last=False)
    return answer
