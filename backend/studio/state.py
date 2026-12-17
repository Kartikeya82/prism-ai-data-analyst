"""Dashboard state: the filter bar and the selections made by clicking tiles.

The cross-filter rule: a click on a bar highlights that bar's tile and filters every other tile.
Selections made on different tiles combine with AND; values within one selection combine with OR.
The state is one plain object, so a run is a pure function of (spec, state, data version).
"""

from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel, ConfigDict, ValidationError

from backend.studio import pages
from backend.studio.spec import SELECTABLE_KINDS, Grain, Spec, Tile, tile_date

UNKNOWN = "Unknown"  # how a missing value is shown, and how it is selected


class DateRange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start: str | None = None  # inclusive, YYYY-MM-DD
    end: str | None = None


class Drill(BaseModel):
    """ "Open details" on a value: the detail page is filtered to the value(s) clicked on `tile`, with
    everything that restricted that tile still applied, so the page's totals equal the clicked value.
    """

    model_config = ConfigDict(extra="forbid")
    tile: str  # the tile the value was clicked on
    values: list[str]  # the value or values (UNKNOWN means missing)
    from_page: str  # where Back goes


class DashboardState(BaseModel):
    model_config = ConfigDict(extra="forbid")
    filters: dict[str, list[str] | DateRange] = {}  # by filter id
    selections: dict[str, list[str]] = {}  # by tile id: the clicked values of a bar
    grain: Grain | None = None  # overrides the grain of every date dimension
    page: str | None = None  # the page on show; left out: the first page
    drill: Drill | None = None  # set on a detail page (or a tooltip) opened from a value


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


def apply(state: DashboardState, action: dict) -> DashboardState:
    """The state after one interaction. The state given is not changed.

    click (one value, replacing), toggle (Ctrl or Cmd click: add or remove one value),
    clear_tile, clear_all (selections and the filter bar, not the grain), set_filter (an empty
    value removes it), remove_filter, set_grain, open_page (a page by id, from nothing), drill (open a
    detail page on the value or values clicked on a tile, from the page named) and back (leave a detail
    page for the page it was opened from). The rules are in tests/studio/interaction_contract.json,
    which the page's tests read too.
    """
    kind = action.get("type")
    tile, value = action.get("tile"), action.get("value")
    selections = {k: list(v) for k, v in state.selections.items()}
    filters = dict(state.filters)
    grain = state.grain
    page, drill = state.page, state.drill
    if kind == "click":
        return click(state, tile, value)
    if kind == "toggle":
        chosen = selections.get(tile, [])
        chosen = [v for v in chosen if v != value] if value in chosen else [*chosen, value]
        if chosen:
            selections[tile] = chosen
        else:
            selections.pop(tile, None)
    elif kind == "clear_tile":
        selections.pop(tile, None)
    elif kind == "clear_all":
        selections, filters = {}, {}
    elif kind == "set_filter":
        empty = value in (None, [], {}) or (isinstance(value, dict) and not any(value.values()))
        if empty:
            filters.pop(action["filter"], None)
        else:
            filters[action["filter"]] = value
    elif kind == "remove_filter":
        filters.pop(action["filter"], None)
    elif kind == "set_grain":
        grain = action["grain"]
    elif kind == "open_page":
        page, drill = action["page"], None
    elif kind == "drill":
        values = action.get("values") or [value]
        page = action["page"]
        drill = Drill(tile=tile, values=list(values), from_page=action["from_page"])
    elif kind == "back":
        page, drill = (drill.from_page if drill else None), None
    else:
        raise StateError([f"'{kind}' is not something that can be done on a dashboard."])
    return DashboardState.model_validate(
        {
            "filters": filters,
            "selections": selections,
            "grain": grain,
            "page": page,
            "drill": drill,
        }
    )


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
    filters = {f.id: f for f in pages.all_filters(spec)}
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
        elif tiles[name].kind not in SELECTABLE_KINDS:
            reasons.append(
                f"'{name}' is not a bar, a line or another chart with groups to pick from, so nothing on it can be selected."
            )
    reasons += _page_problems(spec, given)
    if reasons:
        raise StateError(reasons)
    return given


def _page_problems(spec: Spec, given: DashboardState) -> list[str]:
    reasons = []
    page = pages.get(spec, given.page) if given.page else None
    if given.page and page is None:
        reasons.append(f"There is no page called '{given.page}'.")
    drill = given.drill
    if drill is None:
        return reasons
    dimension = pages.drill_dimension(spec, drill.tile)
    if page is None:
        reasons.append("A drill-through needs the detail page it opens.")
    elif page.kind == "page":
        reasons.append(f"'{page.id}' is an ordinary page, which a value cannot be drilled into.")
    elif dimension is None or dimension.grain:
        reasons.append(
            f"There is no tile '{drill.tile}' with groups of a category column to open details on."
        )
    elif dimension.field != page.field:
        reasons.append(
            f"Tile '{drill.tile}' groups '{dimension.field}', but the page '{page.id}' shows '{page.field}'."
        )
    if not drill.values:
        reasons.append("Say which value to open details for.")
    origin = pages.get(spec, drill.from_page)
    if origin is None:
        reasons.append(f"There is no page called '{drill.from_page}' to go back to.")
    elif origin.kind != "page":
        reasons.append(
            "Details open from an ordinary page only: opened from a detail page, the new page would "
            "lose the value the first one was opened on."
        )
    elif dimension is not None:
        tile = next(t for t in spec.tiles if t.id == drill.tile)
        if pages.page_id(spec, tile) != drill.from_page:
            reasons.append(f"Tile '{drill.tile}' is not on the page '{drill.from_page}'.")
    return reasons


def _binds(spec: Spec, f, tile: Tile) -> bool:
    """Whether the filter bar's filter `f` applies to `tile`."""
    if f.applies_to is not None:
        return tile.id in f.applies_to
    if f.kind == "date":  # a date filter belongs to the date field it is on
        return tile_date(spec, tile) == f.field
    return True


def conditions(spec: Spec, state: DashboardState, tile_id: str) -> list[Condition]:
    """What restricts `tile_id`: the filter bar's filters that apply to it, and the selections on
    every other tile."""
    tile = next(t for t in spec.tiles if t.id == tile_id)
    found = _own_conditions(spec, state, tile)
    drill = state.drill
    if drill and state.page and pages.page_id(spec, tile) == state.page:
        # A detail page (or a tooltip): what restricted the clicked tile still applies, and the value.
        source = next(t for t in spec.tiles if t.id == drill.tile)
        d = next(d for d in spec.dimensions if d.id == source.dimension)
        found += [c for c in _own_conditions(spec, state, source) if c not in found]
        found.append(Condition(d.field, values=tuple(drill.values)))
    return found


def _own_conditions(spec: Spec, state: DashboardState, tile: Tile) -> list[Condition]:
    """The filters that reach `tile` (the dashboard's and its page's) and the selections on the other
    tiles of its page."""
    found = []
    for f in pages.filters_for(spec, tile):
        value = state.filters.get(f.id)
        if not _binds(spec, f, tile):
            continue
        if isinstance(value, DateRange) and (value.start or value.end):
            found.append(Condition(f.field, start=value.start, end=value.end))
        elif isinstance(value, list) and value:
            found.append(Condition(f.field, values=tuple(value)))
    dimensions = {d.id: d for d in spec.dimensions}
    here = pages.page_id(spec, tile)
    for other in spec.tiles:
        picked = state.selections.get(other.id)
        if (
            other.id != tile.id
            and picked
            and other.dimension
            and pages.page_id(spec, other) == here
        ):
            d = dimensions[other.dimension]
            grain = (state.grain or d.grain) if d.grain else None
            found.append(Condition(d.field, values=tuple(picked), grain=grain))
    return found


def describe(spec: Spec, state: DashboardState, tile_id: str) -> list[str]:
    """The restrictions on `tile_id`, in words, for "No data for this selection"."""
    tile = next(t for t in spec.tiles if t.id == tile_id)
    drill = state.drill
    if drill and state.page and pages.page_id(spec, tile) == state.page:
        source = next(t for t in spec.tiles if t.id == drill.tile)
        d = next(d for d in spec.dimensions if d.id == source.dimension)
        said = [f"{d.field}: {', '.join(drill.values)}"]
        return said + [w for w in _own_words(spec, state, source) if w not in said]
    return _own_words(spec, state, tile)


def _own_words(spec: Spec, state: DashboardState, tile: Tile) -> list[str]:
    said = []
    for f in pages.filters_for(spec, tile):
        value = state.filters.get(f.id)
        if not _binds(spec, f, tile):
            continue
        if isinstance(value, DateRange) and (value.start or value.end):
            span = (
                f"{value.start} to {value.end}"
                if value.start and value.end
                else f"from {value.start}" if value.start else f"until {value.end}"
            )
            said.append(f"{f.field}: {span}")
        elif isinstance(value, list) and value:
            said.append(f"{f.field}: {', '.join(value)}")
    here = pages.page_id(spec, tile)
    for other in spec.tiles:
        picked = state.selections.get(other.id)
        if (
            other.id != tile.id
            and picked
            and other.dimension
            and pages.page_id(spec, other) == here
        ):
            said.append(f"{other.title or other.id}: {', '.join(picked)}")
    return said
