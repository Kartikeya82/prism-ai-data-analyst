"""The dashboard spec (Studio plan, Week 1): the dataset, the measures and dimensions, the filters,
and the tiles with their layout. A spec is plain data; nothing in it is code.

`parse` returns a Spec or raises SpecError whose `reasons` are sentences a person can act on.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

SPEC_VERSION = 1
ColumnType = Literal["numeric", "categorical", "datetime", "boolean"]


class _Part(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a misspelt setting is an error, not ignored


class Column(_Part):
    name: str
    type: ColumnType


class DatasetRef(_Part):
    dataset_id: str
    version: str  # which state of the data the dashboard was built on
    columns: list[Column]  # the schema at that version, for the compatibility check


class Measure(_Part):
    id: str
    op: Literal["sum", "count"]
    field: str | None = None  # a count with no field counts rows


class Dimension(_Part):
    id: str
    field: str


class Filter(_Part):
    id: str
    field: str
    kind: Literal["category", "date"]


class Tile(_Part):
    id: str
    kind: Literal["kpi", "bar"]
    measure: str
    dimension: str | None = None
    title: str = ""


class Place(_Part):
    tile: str
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    w: int = Field(ge=1)
    h: int = Field(ge=1)


class Spec(_Part):
    spec_version: int = SPEC_VERSION
    dataset: DatasetRef
    measures: list[Measure] = []
    dimensions: list[Dimension] = []
    filters: list[Filter] = []
    tiles: list[Tile] = []
    layout: list[Place] = []


class SpecError(ValueError):
    def __init__(self, reasons: list[str]):
        super().__init__(" ".join(reasons))
        self.reasons = reasons


def _where(location: tuple) -> str:
    return ".".join(f"[{part + 1}]" if isinstance(part, int) else str(part) for part in location)


def _plain(error: dict) -> str:
    where = _where(error["loc"])
    kind = error["type"]
    if kind == "missing":
        return f"'{where}' is required."
    if kind == "extra_forbidden":
        return f"'{where}' is not a setting Studio knows."
    if kind == "literal_error":
        return f"'{where}' must be one of {error['ctx']['expected']}."
    return f"'{where}': {error['msg']}."


def _duplicates(kind: str, ids: list[str]) -> list[str]:
    return [f"Two {kind} are called '{i}'." for i in sorted({i for i in ids if ids.count(i) > 1})]


def problems(spec: Spec) -> list[str]:
    """Everything wrong with how the parts refer to one another and to the data."""
    found = []
    if spec.spec_version != SPEC_VERSION:
        found.append(
            f"This dashboard was saved as spec version {spec.spec_version}; "
            f"this Studio reads version {SPEC_VERSION}."
        )
    kinds = {c.name: c.type for c in spec.dataset.columns}
    measures = {m.id: m for m in spec.measures}
    dimensions = {d.id for d in spec.dimensions}
    tiles = {t.id for t in spec.tiles}
    found += _duplicates("measures", [m.id for m in spec.measures])
    found += _duplicates("dimensions", [d.id for d in spec.dimensions])
    found += _duplicates("filters", [f.id for f in spec.filters])
    found += _duplicates("tiles", [t.id for t in spec.tiles])

    for m in spec.measures:
        if m.field is not None and m.field not in kinds:
            found.append(
                f"Measure '{m.id}' uses the column '{m.field}', which the dataset does not have."
            )
        elif m.op == "sum" and m.field is None:
            found.append(f"Measure '{m.id}' adds up a column but names none.")
        elif m.op == "sum" and kinds[m.field] != "numeric":
            found.append(f"Measure '{m.id}' adds up '{m.field}', which is not a number column.")
    for d in spec.dimensions:
        if d.field not in kinds:
            found.append(
                f"Dimension '{d.id}' uses the column '{d.field}', which the dataset does not have."
            )
    for f in spec.filters:
        if f.field not in kinds:
            found.append(
                f"Filter '{f.id}' uses the column '{f.field}', which the dataset does not have."
            )
        elif f.kind == "date" and kinds[f.field] != "datetime":
            found.append(f"Filter '{f.id}' is a date range, but '{f.field}' is not a date column.")
        elif f.kind == "category" and kinds[f.field] not in ("categorical", "boolean"):
            found.append(
                f"Filter '{f.id}' lists categories, but '{f.field}' is not a category column."
            )
    for t in spec.tiles:
        if t.measure not in measures:
            found.append(f"Tile '{t.id}' uses the measure '{t.measure}', which is not defined.")
        if t.dimension is not None and t.dimension not in dimensions:
            found.append(f"Tile '{t.id}' uses the dimension '{t.dimension}', which is not defined.")
        if t.kind == "bar" and t.dimension is None:
            found.append(f"Tile '{t.id}' is a bar, so it needs a dimension.")
        if t.kind == "kpi" and t.dimension is not None:
            found.append(f"Tile '{t.id}' is a number, so it cannot have a dimension.")
    for place in spec.layout:
        if place.tile not in tiles:
            found.append(f"The layout places a tile '{place.tile}' that does not exist.")
    return found


def parse(raw: dict) -> Spec:
    try:
        spec = Spec.model_validate(raw)
    except ValidationError as error:
        raise SpecError([_plain(e) for e in error.errors()]) from None
    if found := problems(spec):
        raise SpecError(found)
    return spec
