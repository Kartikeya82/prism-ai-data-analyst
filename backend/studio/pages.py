"""Pages (Studio v2, Week 13): which tiles and filters belong to which page, and what makes a page valid.

A dashboard has one or more pages. A tile is on the page it names, or on the first page if it names
none. A filter in `spec.filters` is a dashboard filter and reaches every page; a filter inside a page
is a page filter and reaches that page's tiles only, so it cannot leak to another page. A click on a
tile selects among that tile's page only. Detail pages (drill-through) and tooltip pages are not
tabs: a detail page opens from a value, a tooltip appears on hover.
"""

from backend.studio.spec import (
    SELECTABLE_KINDS,
    TOOLTIP_KINDS,
    TOOLTIP_TILES,
    Filter,
    Page,
    Spec,
    Tile,
    field_kinds,
)


def first_id(spec: Spec) -> str:
    return spec.pages[0].id


def page_id(spec: Spec, tile: Tile) -> str:
    return tile.page or first_id(spec)


def get(spec: Spec, page: str) -> Page | None:
    return next((p for p in spec.pages if p.id == page), None)


def tiles_on(spec: Spec, page: str) -> list[Tile]:
    return [t for t in spec.tiles if page_id(spec, t) == page]


def all_filters(spec: Spec) -> list[Filter]:
    """The dashboard's filters, then each page's."""
    return [*spec.filters, *(f for p in spec.pages for f in p.filters)]


def filters_for(spec: Spec, tile: Tile) -> list[Filter]:
    """The filters that can reach `tile`: the dashboard's and its own page's."""
    return [*spec.filters, *get(spec, page_id(spec, tile)).filters]


def current(spec: Spec, state) -> str:
    """The page a run is for: the one the state names, else the first."""
    return state.page if state.page and get(spec, state.page) else first_id(spec)


def run_tiles(spec: Spec, state) -> list[Tile]:
    return tiles_on(spec, current(spec, state))


def drill_dimension(spec: Spec, tile_id: str):
    """The dimension of a tile a value can be clicked on, or None."""
    tile = next((t for t in spec.tiles if t.id == tile_id), None)
    if tile is None or tile.kind not in SELECTABLE_KINDS or tile.dimension is None:
        return None
    return next((d for d in spec.dimensions if d.id == tile.dimension), None)


def _column_kinds(spec: Spec) -> dict[str, str]:
    """The fields a page can be about: the main columns, and a linked table's as `alias.column`."""
    return field_kinds(spec)


def problems(spec: Spec) -> list[str]:
    """Everything wrong with the pages, the tiles' places on them, and the hierarchies."""
    found = []
    kinds = _column_kinds(spec)
    if not spec.pages:
        return ["A dashboard needs at least one page."]
    ids = [p.id for p in spec.pages]
    for i in sorted({i for i in ids if ids.count(i) > 1}):
        found.append(f"Two pages are called '{i}'.")
    if spec.pages[0].kind != "page":
        found.append(
            f"The first page ('{spec.pages[0].id}') must be an ordinary page: it is what opens first, "
            "and what a tile with no page is on."
        )
    tiles_by_page: dict[str, list[Tile]] = {p.id: [] for p in spec.pages}
    for t in spec.tiles:
        if t.page is not None and t.page not in tiles_by_page:
            found.append(f"Tile '{t.id}' is on a page '{t.page}' that does not exist.")
        else:
            tiles_by_page[page_id(spec, t)].append(t)
    for page in spec.pages:
        found += _page_problems(spec, page, kinds, tiles_by_page[page.id])
    found += _tooltip_links(spec)
    found += _hierarchy_problems(spec, {c.name: c.type for c in spec.dataset.columns})
    return found


def _page_problems(spec: Spec, page: Page, kinds: dict, tiles: list[Tile]) -> list[str]:
    found = []
    if page.kind == "page":
        if page.field is not None:
            found.append(
                f"Page '{page.id}' is an ordinary page, so it has no column it is filtered to."
            )
    else:
        what = "detail" if page.kind == "detail" else "tooltip"
        if page.field is None:
            found.append(f"The {what} page '{page.id}' needs the column whose value it shows.")
        elif page.field not in kinds:
            found.append(
                f"The {what} page '{page.id}' uses the column '{page.field}', which the dataset does not have."
            )
        elif kinds[page.field] not in ("categorical", "boolean"):
            found.append(
                f"The {what} page '{page.id}' is filtered to '{page.field}', which is not a category column."
            )
        if page.filters:
            found.append(f"The {what} page '{page.id}' cannot have filters of its own.")
    for f in page.filters:
        on = {t.id for t in tiles}
        for tile_id in f.applies_to or []:
            if tile_id not in on:
                found.append(
                    f"Filter '{f.id}' is on page '{page.id}' but is bound to '{tile_id}', which is not on that page."
                )
    if page.kind == "tooltip":
        if len(tiles) > TOOLTIP_TILES:
            found.append(
                f"The tooltip page '{page.id}' has {len(tiles)} tiles; a tooltip is small, so at most {TOOLTIP_TILES}."
            )
        for t in tiles:
            if t.kind not in TOOLTIP_KINDS:
                found.append(
                    f"Tile '{t.id}' is on the tooltip page '{page.id}' but is a {t.kind}; a tooltip holds only "
                    f"{', '.join(TOOLTIP_KINDS)} tiles."
                )
            if t.tooltip:
                found.append(
                    f"Tile '{t.id}' is on a tooltip page, which cannot have a tooltip of its own."
                )
    return found


def _tooltip_links(spec: Spec) -> list[str]:
    found = []
    for t in spec.tiles:
        if t.tooltip is None:
            continue
        page = get(spec, t.tooltip)
        if page is None or page.kind != "tooltip":
            found.append(
                f"Tile '{t.id}' shows the tooltip '{t.tooltip}', which is not a tooltip page."
            )
            continue
        home = get(spec, page_id(spec, t))
        if home is not None and home.kind != "page":
            found.append(
                f"Tile '{t.id}' is on the {home.kind} page '{home.id}', where a tooltip would not keep the value "
                "the page was opened on; tooltips are shown on ordinary pages only."
            )
            continue
        dimension = drill_dimension(spec, t.id)
        if dimension is None or dimension.grain:
            found.append(
                f"Tile '{t.id}' has a tooltip, so it needs a bar, line or other chart of groups of a "
                "category column (not a date grouped by year, quarter or month)."
            )
        elif dimension.field != page.field:
            found.append(
                f"Tile '{t.id}' groups '{dimension.field}', but the tooltip page '{page.id}' is filtered to '{page.field}'."
            )
    return found


def _hierarchy_problems(spec: Spec, kinds: dict) -> list[str]:
    found = []
    ids = [h.id for h in spec.hierarchies]
    for i in sorted({i for i in ids if ids.count(i) > 1}):
        found.append(f"Two hierarchies are called '{i}'.")
    for h in spec.hierarchies:
        if len(h.levels) < 2:
            found.append(
                f"Hierarchy '{h.id}' needs at least two levels, such as a category and a sub-category."
            )
        if len(set(h.levels)) != len(h.levels):
            found.append(f"Hierarchy '{h.id}' names the same column twice.")
        for level in h.levels:
            if level not in kinds:
                found.append(
                    f"Hierarchy '{h.id}' uses the column '{level}', which the dataset does not have."
                )
            elif kinds[level] not in ("categorical", "boolean"):
                found.append(f"Hierarchy '{h.id}' uses '{level}', which is not a category column.")
    return found


def flatten(spec: Spec, state) -> tuple[Spec, object]:
    """One ordinary page as a spec of its own, for the exports that have a single canvas.

    The page's own filters become dashboard filters (only its tiles are left, so they reach no others)
    and selections on tiles of other pages are dropped. A detail or tooltip page is not exported on
    its own, so the first page stands in for it. Returns the spec and the state to run it with.
    """
    chosen = get(spec, current(spec, state))
    if chosen is None or chosen.kind != "page":
        chosen = spec.pages[0]
    tiles = tiles_on(spec, chosen.id)
    keep = {t.id for t in tiles}
    flat = spec.model_copy(
        update={
            "tiles": tiles,
            "layout": [p for p in spec.layout if p.tile in keep],
            "filters": [*spec.filters, *chosen.filters],
            "pages": [chosen.model_copy(update={"filters": []})],
        }
    )
    kept = state.model_copy(
        update={
            "page": None,
            "drill": None,
            "selections": {k: v for k, v in state.selections.items() if k in keep},
        }
    )
    return flat, kept
