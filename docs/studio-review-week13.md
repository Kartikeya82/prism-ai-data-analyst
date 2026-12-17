# Independent review of Studio Week 13

Reviewed 17-18 Dec 2026 on the branch `worktree-agent-a6284100cbd9c7033` (worktree
`.claude/worktrees/agent-a6284100cbd9c7033`), brought up to main's `a715018` (Merge Studio Week 13). Not pushed, not
tagged. The aim was to break Week 13 (pages, page filters, hierarchies, drill-through, tooltips, spec version 2, the
Power BI pages), not to confirm it.

## What was done

- Read `pages.py`, `hierarchies.py`, `migrations.py`, the page rules in `spec.py`, `state.py`, `store.py`, the new
  routes in `api.py`, `patches.py`, `rules.py` (`_add_page`), `powerbi/pbir.py`, and on the page `pages.ts`,
  `interactions.ts` (`prune`), `ChipRow.tsx`, `Canvas.tsx`, `PageTabs.tsx`, `StudioPage.tsx` (tooltip cache).
- Probed through `/api/studio` on both benchmark datasets: page filters (no leak to other pages, through selections
  or detail pages), drill-through from both ordinary pages under a date range, page filters and selections, on
  "Unknown" (the hard data's missing region) and on "north" next to "North" (every total equal to the clicked value);
  Week 10-12 tiles on a detail page (a share of both kinds, a rank, a combo, small multiples, a waterfall: all done
  and every check passed); HTML export of each page, of a detail page and with another page's filter set; odd
  states (a detail page with no value, an empty value list, a tooltip page as the page); the hierarchy check with
  bad `levels`, on an unsound pair in both directions, and its proposals.
- Sent 60 "add a page ..." requests per dataset through the edit endpoint with the model switched off (odd names,
  duplicates, a 450-character name, punctuation only, Unicode, markup, paths), applying each patch.
- Opened every Power BI export in Desktop 2.161.851.0 (dashboards 1-9 again, and two new multi-page ones), and
  each page of the new ones on its own.

## Bugs found and fixed

Each has a test that failed before its fix and passes after it.

| # | Bug | Fix | Test |
|---|---|---|---|
| A | **Undo was stuck on an old dashboard.** Opening a version 1 dashboard migrated it and saved the result as a new history step; undoing to an older (version 1) step migrated and saved it again as a new step, so redo was lost and Undo returned the same spec for ever | the migration rewrites the current history entry in place (`store.rewrite`), adding no step | `test_studio_week13_review.py` |
| B | **A tooltip on a tile of a detail page lost the detail page's value**: `POST /tooltip` replaced the page's drill by its own, so on "West details" the tooltip for C1 showed C1 over every region | refused by the spec with a reason: tooltips are on ordinary pages only | same |
| C | **"Open details" from a detail page lost the first value**: the second page showed C1 over every region, not West and C1 (the state holds one drill); Back then landed on a detail page with no value | the state is refused (details open from an ordinary page only) and the page offers "Open details" on ordinary pages only | same |
| D | Adding a tile whose `page` names the first page explicitly placed it at the top of the page, over the tiles with no page, and the patch was refused for an overlap (a model proposal could hit this) | `_place` treats "no page" as the first page | same |
| E | After an edit that changed the tile a detail page was opened from (another column, or a number tile), `prune` kept the drill and every run of the page was refused | `prune` keeps a drill only while its tile can still open that page | `frontend/src/studio/week13Review.test.ts` |
| F | A detail page's chips showed the value and the dashboard filters, but not the clicked page's own filters or the selections on its other tiles, which restrict every total on the page | the chips show what is carried over | same |
| G | Power BI: page ids that differ only in punctuation (`a-b`, `a_b`) or past 37 characters got one folder: one `page.json` overwrote the other and both pages' visuals were drawn on one page | page names get a number when they would collide | `test_studio_week13_review_powerbi.py` |
| H | Power BI: the tooltip page's column was written without `howCreated`; Desktop showed it as an ordinary page filter ("region is (All)") and left the Tooltip well empty | `howCreated: Drillthrough` on the tooltip filter too; seen in Desktop to move the column into the Tooltip well (`powerbi/shots/dashboard10_tip_wells.png`) | same |
| I | `POST /hierarchies/check` with a list inside `levels` was a server error (unhashable type) | refused with 422 | same |
| J | **The hierarchy check could not run on Spark when a column holds nulls** (the hard data's region): Spark's subset refused both queries (ORDER BY without NULLS FIRST or LAST). Week 13's subset test passed an empty set of nullable columns, and the check was never run on Spark. A large Parquet file (sent to Spark by rule) would have answered every check, and every save of a hierarchy, with "could not be checked" | `NULLS LAST` on both ORDER BY clauses (no nulls are sorted there: the result is the same) | `test_studio_week13_review.py` (subset with nullable columns, runs without Spark), `test_studio_week13_review_spark.py` (the check run on local Spark and DuckDB, both datasets, three level pairs: identical answers) |

No existing test was changed. The Power BI harness was extended (below).

## Bugs found and not fixed

- **A detail page opened with no value** (`{"page": "details"}` sent to the API) runs its tiles over all the data,
  titled as the detail page. The page never sends it (`prune` drops it), and a state link is pruned too; only a
  hand-made request gets it. Refusing it in `state.parse` would be one line, but it changes what the API accepts.
- **A saved hierarchy is never checked again.** New data can break it and nothing says so; it drives nothing yet.
- **Plain English:** "add a page called ../../etc" names the page "/../etc" (the rule strips leading dots);
  "please add a page called X", "could you ...", "add a page called" with no name, "add a detail page for region",
  "remove/rename a page", "drill into North" all go to the model (with the model off: "could not be reached"). A
  title may hold a tab character. Not wrong numbers; the builder listed most as not built.
- **A page filter cannot be removed by a patch** (`patches.KINDS["filter"]` is the dashboard's filters only), so
  "remove the filter X" says there is none when X is a page filter.
- **The HTML export's spec keeps a tile's `tooltip`** after `flatten` drops the tooltip page (the flattened spec
  fails `spec.problems`). Nothing re-checks it, so the export works; noted only.
- **Frontend tooltip cache** (`StudioPage`), from reading the code, not reproduced: a hover answer that arrives
  after an edit would still be shown once for the same tile and value (the cache itself is cleared on every spec or
  data version change, so it holds no stale cards). The engine is not in the
  cache key; both engines give the same numbers.

## Power BI Desktop

Desktop 2.161.851.0, run by `python -m tests.studio.powerbi.compare` (Desktop was not open before; every copy it
opened was closed by the harness). Results: `tests/studio/powerbi_results.md`, section "Week 13".

- The harness now runs only the tiles of the page on show (a run is for one page), and `dashboards.py` gained
  dashboard 10 (clean data: two ordinary pages, a page filter, a detail page on region with a share, a rank, a
  combo and a month line, a tooltip page) and dashboard 11 (hard data: a detail page on status including Unknown,
  with the undated rows in a month line and a waterfall; a tooltip page on currency with a bar). Each state on a
  detail page is Studio's drill (value plus carried-over filters and selections); each tooltip state is what
  `POST /tooltip` runs.
- All eleven dashboards: 444 tile-state comparisons, **0 mismatches**, 14 known differences. Dashboards 1-9 as in
  the Weeks 10-12 review (395 comparisons, the same 13 known differences, so the page-name change left one-page
  exports as they were); 10: 30 match; 11: 18 match and 1 known difference (a waterfall step for USD that is 0 in Power BI and absent in
  Studio, the Week 12 kind).
- Seen in Desktop (screenshots in `tests/studio/powerbi/shots/`, `dashboard10_*`, `dashboard11_*`): every page
  opens; the detail page shows its column in the **Drill through** well (so `howCreated: Drillthrough` and the
  page binding are accepted); the tooltip page shows the **Tooltip** section, and after fix H its column in the
  Tooltip well; the synced dashboard slicers are drawn on the detail page.

## What could not be verified

- **Whether a drill-through in Desktop carries the same totals as Studio.** The comparison runs the exported
  measures under the filters Studio applies; it does not right-click "Drill through" in Desktop. The binding is
  written with `acceptsFilterContext: Default`, which Microsoft's schema describes as "Flows filter context" (the
  "Keep all filters" switch on); the switch itself was cut off in every screenshot (Desktop's window is wider than
  the screen allows), as were the page tabs (so the hidden-page icon was not seen).
- **That the tooltip page appears on hover** and its size (320 x 240) as drawn, and **that the slicers are synced**
  (the Sync slicers pane was not opened). Desktop loaded all of it without a message.
- **A dashboard filter bound to some tiles only** (`applies_to`) with a drill-through: Studio carries it only if it
  restricted the clicked tile; whether Desktop's drill-through passes a slicer that does not interact with the
  clicked visual was not tried.
- **The page in a browser:** no Vite dev server was started; `vite.config.ts` fixes the proxy at port 8000 (the
  user's backend, from the main checkout), so it cannot be pointed at a backend of this branch without editing the
  config, and no browser tool was available. The frontend fixes are covered by
  unit tests only.
- The Spark cluster (Docker) path was not run; local Spark was.

## Tests run

| Run | Result |
|---|---|
| `tests/studio` without the six Spark files (at `c354b5d`, before fix J) | 670 passed, 2 skipped (data-specific: refunds and the 1,000-product cut exist on the hard data only), 0 failed, 39 min |
| The six Spark files (`test_studio_spark`, `_calculations_spark`, `_charts_spark`, `_advanced_spark`, `_pages_spark`, `_week13_review_spark`), at `c354b5d` | 63 passed, 2 failed: bug J on the hard data |
| After fix J: the hierarchy tests of `test_studio_pages.py` and `test_studio_week13_review.py` | 13 passed |
| After fix J: `test_studio_pages_spark.py` and `test_studio_week13_review_spark.py` on local Spark | 15 passed |
| Frontend: `tsc -p tsconfig.app.json`, `eslint src`, `vitest run` | exit 0, exit 0, 115 passed in 8 files |
| Power BI Desktop harness, all eleven dashboards | 0 mismatches (details above) |

The whole-repository suite was not run (by the brief).

## Needs the user's yes

1. **Undo past a migration**: an old dashboard's history entry is rewritten in place when it is opened (no
   "Brought up to the current spec version" step any more).
2. **No tooltip on a detail page's tiles** (B) and **no "Open details" from a detail page** (C). The alternative is a
   chain of drills (a detail page opened from a detail page keeping both values, and Back going one step), which
   needs a state change on both sides.
3. **Power BI tooltip field** written as `howCreated: Drillthrough` (the only value Desktop was seen to accept for
   it).
4. **The chips on a detail page** list what it carries over from the page it was opened on; removing one changes
   that page's state too.
5. **`NULLS LAST` in the hierarchy queries** (J), so Spark may run them.
6. The not-fixed items above: refuse a detail page with no value in the API, recheck hierarchies on new data,
   remove a page filter by patch.
