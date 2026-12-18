"""A plain-English request to change a dashboard: answered by rule when it is a common edit, by a
model's tool calls when it is not, and with a question when it could mean more than one thing.

The answer is never an applied change. It is one of:
  {"kind": "patch", "patch": ops, "summary", "lines", "state", "source"}   a change to confirm
  {"kind": "ask", "question", "choices": [{"label", "request"}]}           choose, then ask again
  {"kind": "none", "message"}                                              nothing to change, and why
Whatever the source, the patch is checked and applied to a copy of the spec first; one that fails
is refused with the reasons and never offered.
"""

from backend.studio import charts, patches, profile, rules
from backend.studio import state as states
from backend.studio.spec import parse
from orchestration import studio_tools


def _state_lines(spec: dict, state: dict) -> list[str]:
    said = []
    for filter_id, value in (state or {}).get("filters", {}).items():
        field = next((f["field"] for f in spec["filters"] if f["id"] == filter_id), filter_id)
        shown = (
            f"{value['start']} to {value['end']}" if isinstance(value, dict) else ", ".join(value)
        )
        said.append(f"Show only {field}: {shown}.")
    return said


def _proposal(
    spec: dict, ops: list[dict], state: dict, source: str, data: dict | None = None
) -> dict:
    try:
        patch = patches.parse_patch({"ops": ops}) if ops else None
        new = patches.apply(spec, patch) if patch else spec
        if state:
            states.parse(parse(new), state)
        if data and patch and (reasons := charts.profile_problems(parse(new), data)):
            raise patches.PatchError(reasons)  # a pie or stack the data's columns rule out
    except (patches.PatchError, states.StateError) as error:
        return {"kind": "none", "message": "That change would not work: " + " ".join(error.reasons)}
    count = len((state or {}).get("filters", {}))
    sets = f"Sets {count} filter value{'s' if count != 1 else ''}." if count else ""
    return {
        "kind": "patch",
        "patch": ops,
        "summary": " ".join(x for x in (patches.summary(patch) if patch else "", sets) if x),
        "lines": (patches.lines(spec, patch) if patch else []) + _state_lines(new, state),
        "state": state or None,
        "source": source,
    }


def _unused(spec: dict, ops: list[dict]) -> str:
    """The first measure or dimension the ops add that no tile of the result would use, or ""."""
    try:
        new = patches.apply(spec, patches.parse_patch({"ops": ops}))
    except patches.PatchError:
        return ""  # refused with its own reasons by _proposal
    measures = {i for t in new["tiles"] for i in ([t.get("measure")] + t.get("measures", []))}
    measures |= {
        m.get(k)
        for m in new["measures"]
        if m["id"] in measures
        for k in ("numerator", "denominator", "of")
    }
    dimensions = {t.get("dimension") for t in new["tiles"]}
    for op in ops:
        if op["op"] == "add" and op["kind"] == "measure" and op["id"] not in measures:
            return f"the measure '{op['id']}'"
        if op["op"] == "add" and op["kind"] == "dimension" and op["id"] not in dimensions:
            return f"the dimension '{op['id']}'"
    return ""


def respond(request: str, spec: dict, dataset_id: str, page: str | None = None) -> dict:
    data = profile.with_tables(profile.build(dataset_id), spec)
    got = rules.handle(request, spec, data)
    if isinstance(got, rules.Ask):
        return {
            "kind": "ask",
            "question": got.question,
            "choices": [{"label": label, "request": again} for label, again in got.choices],
        }
    if isinstance(got, rules.Say):
        return {"kind": "none", "message": got.message}
    if isinstance(got, rules.Edit):
        return _proposal(spec, got.ops, got.state, got.source, data)
    try:
        answer = studio_tools.propose(request, spec, profile.brief(data), *([page] if page else []))
    except studio_tools.ToolError as error:
        return {"kind": "none", "message": str(error)}
    except (
        Exception
    ) as error:  # the model is outside Prism: a missing key, a limit, a network failure
        if "validation failed" in str(error):  # the provider refused the model's own tool call
            return {
                "kind": "none",
                "message": "The model's answer could not be used. Try saying it another way.",
            }
        return {"kind": "none", "message": f"The model could not be reached: {error}"}
    if "message" in answer:
        return {"kind": "none", "message": answer["message"]}
    unused = _unused(spec, answer["ops"])
    if unused:  # a measure or dimension that no tile shows would change nothing the person can see
        return {
            "kind": "none",
            "message": f"The change would add {unused} but no tile would show it. Say what to show, for example 'add a bar chart of ...'.",
        }
    return _proposal(spec, answer["ops"], {}, "model", data)
