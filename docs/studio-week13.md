# Prism Studio Week 13: pages and navigation

Built 17 Dec 2026 on the branch `worktree-agent-a689adcb3eb7a3b7d`, from main's merge of the Weeks 10-12 review
(`1e9aedd`). Not pushed, not tagged.

## What was built

**Pages in the spec.** The spec is version 2. It gains `pages` (each `{id, title, kind, field, filters}`) and
`hierarchies`; a tile gains `page` (left out: the first page) and `tooltip` (a tooltip page's id). A version 1
spec is migrated by `migrations.py` step 1 to 2 (one page, `page1`, and no hierarchies; its tiles keep no page,
which means the first page). `spec.parse` migrates an older spec it is given, so a saved dashboard, an old
request body and the stored-spec tests all still read. The first page must be an ordinary page. The layout may
reuse the same places on different pages (the overlap check is per page).

**Page filters.** A filter in `spec.filters` is a dashboard filter and reaches every page. A filter inside a
page reaches that page's tiles only (`pages.filters_for`, used by `state.conditions`, `describe` and the
filter bar), so it cannot leak. A click on a tile selects among that tile's page only. State gains `page` (the
page on show; a run is for that page's tiles only) and `drill`.

**Drill-through.** A page of kind `detail` names a `field` (a category column). "Open details" appears on a tile
once a value is picked, if the tile groups that column (not a date grain) and a detail page exists for it. The
state becomes `{page: <detail>, drill: {tile, values, from_page}}`. The detail page's tiles are restricted by
the value *and* by everything that restricted the clicked tile (the dashboard filters, the clicked tile's page
filters and the selections on the other tiles of its page), so a total on the detail page equals the clicked
value. The filter chips show the value first (removing it goes Back) and then what was carried over. Tests run
every bar of both datasets (including "Unknown", the missing region, on the hard data), and again under a date
range and a selection.

**Tooltips.** A page of kind `tooltip` (at most 4 tiles, only number, bar or line tiles) names a `field`; a
tile with `tooltip: <page>` shows it when the pointer rests on one of its values. `POST /dashboards/{id}/tooltip`
runs the tooltip page's tiles for the value, under what restricts the hovered tile, and returns them. The
run cache (`runner._ask`, keyed by data version, engine and SQL) answers a repeat for free: the second hover
sends 0 queries (tested). The page keeps the cards it has fetched for the same state.

**Hierarchies.** `hierarchies.py` and `POST /api/studio/hierarchies/check`. Body `{dataset_id, levels}` (broadest
first): every neighbouring pair is checked with one SQL text that DuckDB and Spark both run (`COUNT(DISTINCT
parent) > 1` per child). The answer holds `ok`, a sentence, and per pair the breaking child values with their
parents (50 at most, `more` says when there are more). Without `levels` the endpoint proposes the pairs of
category columns that hold (only passing pairs are returned; at most 6 columns and 30 pairs are tried). Saving a
spec with a new or changed hierarchy runs the check, and an inconsistent one is refused with 422 and the same
sentence. A missing parent counts as "Unknown"; rows with no child value are left out.

**Power BI export** (`powerbi/pbir.py`): one PBIR page for each Studio page (the first keeps the name
`ReportSection`). A detail page is written as a drill-through page (`type`/`pageBinding` `Drillthrough`, a
parameter bound to a page filter on its column, `acceptsFilterContext: Default`), a tooltip page as a 320 x 240
tooltip page (`Tooltip`), both `HiddenInViewMode`; a tile with a tooltip gets `objects.visualTooltip`
(`type: ReportPage`, `section: <page>`). Dashboard filters are written as a slicer on each ordinary and
detail page, in one sync group; a page filter is a slicer on its own page only. A one-page dashboard is
written exactly as before. Every JSON file validates against the pinned schemas.

**Plain English:** "add a page called Sales details" (rule, patch kind `page`; one undo step). Not built: "drill
into ...", removing or renaming a page, moving a tile to another page. A tile asked for in the Ask box lands on
the page on show (`page` in the ask body).

**Frontend:** `pages.ts` (the page rules, same as the backend), `PageTabs` (tabs, Back, an "Add page" form),
`TooltipCard`, `HierarchyPanel` (two column pickers, Check, Add hierarchy, the breaking rows), `ChipRow` (the
value a detail page is open on, and only the page on show's filters and selections), `Canvas` ("Open details"
once a value is picked, tooltip hover), `interactions.ts` (`open_page`, `drill`, `back`; `prune` keeps filters of
every page and drops a page or value whose page or tile is gone), `statelink.ts` (page and value in the
address). A small additive `onHover` on `PlotFigure`.

## Tests

- `tests/studio/test_studio_pages.py` (60 runs): the migration and reload, the spec's refusals, no leak of a page
  filter or a selection, only the page on show runs, drill-through totals (every bar, plain and under filters),
  tooltips (values, cached, follow the hovered tile's filters), hierarchies (sound, inconsistent with the
  breaking rows checked against pandas, a made-up two-parent child, proposals, refusal on save), undo of
  adding a page, the edit lock, the HTML export of one page, the add-a-page rule.
- `tests/studio/test_studio_pages_powerbi.py`: pages, drill-through and tooltip bindings, slicers and sync
  groups, no interaction across pages, a one-page dashboard unchanged, the export zip.
- `tests/studio/test_studio_pages_spark.py`: a page filter, a detail page and a tooltip are the same on Spark
  and DuckDB; the hierarchy SQL is inside the Spark subset.
- The interaction contract (`interaction_contract.json`) gained 7 cases read by both the backend and the page.
- `frontend/src/studio/pages.test.ts`, `pagesUi.test.tsx`.
- One existing test changed: `test_migration_framework_brings_a_fake_version_zero_up_to_date` asserted the
  current version was 1; it now runs the made-up step 0 together with the real step 1 to 2 and expects the
  current version.

Run on 17 Dec 2026 (not the whole repo suite): 385 passed in 23 minutes across the Week 13 files,
`test_studio_interactions`, `_saving`, `_validation`, `_powerbi`, `_export`, `_ask`, `_gate`, `_units`,
`_charts_powerbi`, `_advanced_powerbi`, `_calculations_powerbi` and `_advanced_spec`. Frontend: `tsc` and `eslint`
clean, `vitest` 111 passed.

## What is not verified

- **Power BI Desktop was not run.** The drill-through and tooltip page bindings, the `visualTooltip` object, the
  sync groups and the hidden pages pass Microsoft's schemas (which leave the binding's inner details open) but
  were written from the PBIR format as I know it and never opened. Unverified: that Desktop shows the drill-through
  page and its "Drill through" menu, that the tooltip page appears on hover, that a synced slicer on a hidden
  detail page behaves, that `acceptsFilterContext: Default` carries the slicers and selections that Studio carries
  (so a total there equals the clicked value), the tooltip page's size, and that the `howCreated: Drillthrough`
  filter name is accepted.
- The new pages were not clicked through in a browser (no Vite on 4173 was started: the running backend on
  port 8000 is the main checkout's, which lacks the new routes). The components are covered by render tests only.
- The Spark cluster (Docker) path was not run; local Spark was.

## Needs the user's yes

1. **Spec version 2** (pages and hierarchies) and a migration; `spec.parse` migrates older specs it is given. One
   existing test was changed (above).
2. **Drill-through carries the clicked tile's context**: its dashboard filters, its page's filters and the
   selections on its page's other tiles, so the totals match. The detail page shows them as chips. (The other
   reading, the value alone, makes the totals differ as soon as a filter is on.)
3. **A selection is page-scoped**: a click filters the tiles of its own page only. Dashboard filters reach all pages.
4. **"Open details" is a button that appears once a value is picked** (not a right-click menu), and a detail page
   opens only from a category column (not a date grain), and only on tiles that are click-selectable (the Week 12
   charts are not).
5. **Hierarchy limits**: a missing parent counts as "Unknown"; rows with no child are left out; at most 50 breaking
   child values are listed; a hierarchy is checked when it is saved (a new or changed one only), which costs two
   queries. A hierarchy is declared and checked, and used to *propose*; it does not yet drive a drill-down on a
   tile (the plan asks for declaring, checking and refusing only).
6. **Tooltip limits**: at most 4 tiles, number, bar or line only; no tooltip on a tooltip page; it is computed
   when the pointer has rested 250 ms.
7. **The HTML export holds the page on show only** (a detail or tooltip page falls back to the first page); the
   export dialog says so. A one-page-per-file reading was the most conservative.
8. **Power BI**: detail and tooltip pages are written hidden in view mode; a dashboard filter is synced across
   pages through one sync group; the first page's name stays `ReportSection`. Hierarchies are not written to the
   Power BI model (the plan lists only pages, drill-through filters and tooltip pages).
9. **`prune` now keeps selections on bar and line tiles only, as before** (the Week 11 list of selectable kinds is
   longer; a selection on a pie is dropped after an edit). Noticed, not changed.
10. Not built: plain-English "drill into ...", removing or renaming a page, moving a tile between pages.
