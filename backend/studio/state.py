"""Dashboard state: the filter bar and the selections made by clicking tiles.

The cross-filter rule: a click on a bar highlights that bar's tile and filters every other tile.
Selections made on different tiles combine with AND; values within one selection combine with OR.
The state is one plain object, so a run is a pure function of (spec, state, data version).
"""

from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel, ConfigDict, ValidationError

from backend.studio.spec import Grain, Spec

UNKNOWN = "Unknown"  # how a missing value is shown, and how it is selected


class DateRange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start: str | None = None  # inclusive, YYYY-MM-DD
    end: str | None = None


class DashboardState(BaseModel):
    model_config = ConfigDict(extra="forbid")
    filters: dict[str, list[str] | DateRange] = {}  # by filter id
    selections: dict[str, list[str]] = {}  # by tile id: the clicked values of a bar
    grain: Grain | None = None  # overrides the grain of every date dimension


class StateError(ValueError):
    def __init__(self, reasons: list[str]):
        super().__init__(" ".join(reasons))
        self.reasons = reasons


@dataclass(frozen=True)
class Condition:
    """One restriction on a column: a set of values (UNKNOWN means missing) or a day range."""

    field: str
    values: tuple[str, ...] = ()
    start: str | None = None
    end: str | None = None
    grain: Grain | None = None  # values are then date groups such as "2026-02", not raw values


def click(state: DashboardState, tile_id: str, value: str) -> DashboardState:
    """Select `value` on a bar; clicking the only selected value clears the tile."""
    selections = {k: list(v) for k, v in state.selections.items()}
    if selections.get(tile_id) == [value]:
        del selections[tile_id]
    else:
        selections[tile_id] = [value]
    return state.model_copy(update={"selections": selections})


def highlighted(state: DashboardState, tile_id: str) -> list[str]:
    return list(state.selections.get(tile_id, []))


def _day(text: str | None, reasons: list[str], where: str) -> None:
    try:
        if text is not None:
            date.fromisoformat(text)
    except ValueError:
        reasons.append(f"The {where} '{text}' is not a date; write it as YYYY-MM-DD.")


def parse(spec: Spec, raw: dict) -> DashboardState:
    """The state, checked against the spec. Raises StateError with sentences for a person."""
    try:
        given = DashboardState.model_validate(raw)
    except ValidationError as error:
        raise StateError(
            [f"The dashboard state is not understood ({error.errors()[0]['msg']})."]
        ) from None
    reasons = []
    filters = {f.id: f for f in spec.filters}
    tiles = {t.id: t for t in spec.tiles}
    for name, value in given.filters.items():
        if name not in filters:
            reasons.append(f"There is no filter called '{name}'.")
        elif filters[name].kind == "date" and not isinstance(value, DateRange):
            reasons.append(f"Filter '{name}' is a date range with a start and an end.")
        elif filters[name].kind == "category" and isinstance(value, DateRange):
            reasons.append(f"Filter '{name}' takes a list of values, not a date range.")
        elif isinstance(value, DateRange):
            _day(value.start, reasons, "start")
            _day(value.end, reasons, "end")
    for name in given.selections:
        if name not in tiles:
            reasons.append(f"There is no tile called '{name}'.")
        elif tiles[name].kind not in ("bar", "line"):
            reasons.append(f"'{name}' is not a bar or a line, so nothing on it can be selected.")
    if reasons:
        raise StateError(reasons)
    return given


def conditions(spec: Spec, state: DashboardState, tile_id: str) -> list[Condition]:
    """What restricts `tile_id`: the filter bar, and the selections on every other tile."""
    found = []
    for f in spec.filters:
        value = state.filters.get(f.id)
        if isinstance(value, DateRange) and (value.start or value.end):
            found.append(Condition(f.field, start=value.start, end=value.end))
        elif isinstance(value, list) and value:
            found.append(Condition(f.field, values=tuple(value)))
    dimensions = {d.id: d for d in spec.dimensions}
    for tile in spec.tiles:
        picked = state.selections.get(tile.id)
        if tile.id != tile_id and picked and tile.dimension:
            d = dimensions[tile.dimension]
            grain = (state.grain or d.grain) if d.grain else None
            found.append(Condition(d.field, values=tuple(picked), grain=grain))
    return found
