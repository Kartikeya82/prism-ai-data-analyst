"""A patch is the only way a plain-English request changes a dashboard: a short list of operations on
tiles, measures, dimensions and filters. It is checked as a list of operations, applied to a copy of
the spec, and the copy is checked with the same rules as any saved spec. A patch that fails any of
that is refused whole; nothing is half applied.
"""

import copy
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.studio.spec import SpecError, parse

KINDS = {
    "tile": "tiles",
    "measure": "measures",
    "dimension": "dimensions",
    "filter": "filters",
    "page": "pages",
}
MAX_OPS = 12


class Op(BaseModel):
    model_config = ConfigDict(extra="forbid")
    op: Literal["add", "change", "remove"]
    kind: Literal["tile", "measure", "dimension", "filter", "page"]
    id: str = Field(min_length=1)
    value: dict | None = None  # add: the whole part; change: the fields to set; remove: none


class Patch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ops: list[Op] = Field(min_length=1, max_length=MAX_OPS)


class PatchError(ValueError):
    def __init__(self, reasons: list[str]):
        super().__init__(" ".join(reasons))
        self.reasons = reasons


def parse_patch(data) -> Patch:
    """A patch from JSON, or PatchError saying what is wrong with it."""
    try:
        return Patch.model_validate(data)
    except ValidationError as error:
        raise PatchError(
            [
                f"The change is not in a form Studio knows ({'; '.join(e['msg'] for e in error.errors()[:2])})."
            ]
        ) from None


def _place(spec: dict, tile: dict) -> dict:
    """Where a new tile goes: under everything else, KPIs small and the rest half the width."""
    first = spec["pages"][0]["id"] if spec.get("pages") else None  # no page named: the first page
    on = tile.get("page") or first
    here = {t["id"] for t in spec["tiles"] if (t.get("page") or first) == on}  # the same page
    bottom = max([p["y"] + p["h"] for p in spec["layout"] if p["tile"] in here], default=0)
    small = tile.get("kind") == "kpi"
    return {"tile": tile["id"], "x": 0, "y": bottom, "w": 3 if small else 6, "h": 2 if small else 4}


def apply(spec: dict, patch: Patch) -> dict:
    """The spec with the patch applied. The input is not changed."""
    new = copy.deepcopy(spec)
    problems = []
    for n, op in enumerate(patch.ops, start=1):
        parts = new[KINDS[op.kind]]
        found = next((p for p in parts if p["id"] == op.id), None)
        if op.op == "add":
            if found is not None:
                problems.append(f"Change {n}: there is already a {op.kind} called '{op.id}'.")
            elif not op.value:
                problems.append(f"Change {n}: a new {op.kind} needs its details.")
            else:
                part = {**op.value, "id": op.id}
                parts.append(part)
                if op.kind == "tile":
                    new["layout"].append(_place(new, part))
        elif found is None:
            problems.append(f"Change {n}: there is no {op.kind} called '{op.id}'.")
        elif op.op == "change":
            if not op.value:
                problems.append(f"Change {n}: nothing to change on {op.kind} '{op.id}'.")
            elif op.value.get("id", op.id) != op.id:
                problems.append(f"Change {n}: a {op.kind}'s name cannot be changed this way.")
            else:
                found.update(op.value)
        else:
            parts.remove(found)
            if op.kind == "tile":
                new["layout"] = [p for p in new["layout"] if p["tile"] != op.id]
    if problems:
        raise PatchError(problems)
    try:
        parse(new)
    except SpecError as error:
        raise PatchError(error.reasons) from None
    return new


def summary(patch: Patch) -> str:
    """ "Adds 1 tile, 1 filter. Changes 1 dimension." in the order add, change, remove."""
    said = []
    for verb, word in (("add", "Adds"), ("change", "Changes"), ("remove", "Removes")):
        counts = {k: sum(1 for o in patch.ops if o.op == verb and o.kind == k) for k in KINDS}
        parts = [f"{n} {k}{'s' if n != 1 else ''}" for k, n in counts.items() if n]
        if parts:
            said.append(f"{word} {', '.join(parts)}.")
    return " ".join(said)


def lines(spec: dict, patch: Patch) -> list[str]:
    """One plain sentence per operation, for the preview the person confirms."""
    said = []
    for op in patch.ops:
        old = next((p for p in spec[KINDS[op.kind]] if p["id"] == op.id), {})
        name = (op.value or {}).get("title") or old.get("title") or op.id
        label = f"{op.kind} '{name}'" if op.kind == "tile" else f"{op.kind} '{op.id}'"
        if op.op == "add":
            said.append(f"Add {label}.")
        elif op.op == "remove":
            said.append(f"Remove {label}.")
        else:
            changed = [
                f"{key}: {old.get(key, 'none')} → {value}"
                for key, value in (op.value or {}).items()
            ]
            said.append(f"Change {label} ({'; '.join(changed)}).")
    return said
