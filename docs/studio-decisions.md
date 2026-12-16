# Prism Studio: decisions

Plan: `Implementation Plan Prism Studio.pdf` (16 Dec 2026), 15 weeks, `v1.5.0` to `v1.8.0`. It refers to a
"Studio add-on plan" for the design decisions; that document is not in this repository, so the rules
below that the plan leaves to it were chosen here and are listed so they can be checked.

## Week 1: the prototype gate (approved 16 Dec 2026)

### Result

The five gate tests pass on both benchmark datasets (`tests/studio/test_studio_gate.py`), so Week 2 may
start. Expected values come from the raw file with pandas, never from Studio. Two of the tests were
checked by breaking the code on purpose (a date range that stops a day early; null regions left
out): each fails, the second on the hard dataset only.

### Where the plan and the repository differ

| Plan | Built | Why |
|---|---|---|
| `backend/registry/` extended with version IDs and schemas | `version_id()` in `backend/data/registry.py`; the schema snapshot is kept in each dashboard's spec | The registry is one file here, not a folder. The ID is a fingerprint of the file (size and modified time), so it changes when the data does and only then. No registry table was added. |
| `frontend/studio/` | `frontend/src/studio/` | The frontend's source folder is `src`. |
| "Speed work from Stage 3: Parquet on upload" before Week 1 | Not there (only Excel sheets are converted) | Stage 3 skipped it because reading was 0.05 s of a 1.6 s answer. Nothing in Week 1 needs it; Week 6's 1 GB timings may. |
| Week 1 endpoint list says load returns an "edit lock" | Not returned | The lock is a Week 4 task. |
| `store.py` is Week 4 | Save and load only, now | The Week 1 endpoints need somewhere to keep a dashboard. History and undo stay in Week 4. |
| `starter.py` is Week 5 | `minimal()`: a total, a breakdown by the first category column, a filter on it | The bare page needs a dashboard to show. Week 5 grows it to 4 to 6 tiles. |
| Existing suite "701 tests" | 878 passed before Week 1 | Counted since then. |

### Choices the plan did not settle

- **Nulls are shown as "Unknown"** (the plan's null policy). The word is a constant. A real value
  spelt "Unknown" in the data would merge with the nulls; this is not handled yet.
- **A run is a background thread** that fills in tiles as they finish; the page polls
  `GET /runs/{id}`. Tiles run one after another. Planning, limits and cancelling are Week 4.
- **Check levels.** A tile is "Spec checked" (no check applied), "Query checked" (its checks passed) or
  "Check failed". Nothing is "Verified" until Week 4's recount on a separate path.
- **Two checks only:** a breakdown adds up to its total; filtering does not add to a measure whose rows
  are never negative. The second does not apply to a sum over a column with negative values, so on the
  hard dataset (refunds) it is skipped, not passed. A bar longer than the 1,000-row result limit skips
  the first for the same reason.
- **Each bar tile and each filtered KPI tile costs one extra query** for its check. Week 4's planner
  removes the duplicates.
- **Refusals** come back as `{"detail": one sentence, "reasons": [each sentence]}`, status 422 for a
  bad spec or state, 409 for a dashboard whose data no longer fits.
- **Compatibility:** Broken when a column the dashboard uses is gone or changed type; Changed when the
  columns differ in any other way; Compatible otherwise.
- **Filters apply to every tile** for now; binding a date filter to one date field is Week 3.
- **The filter's choices on the bare page** are the groups of the first unfiltered run of the bar, as
  there is no options endpoint yet. Week 3's filter bar needs one.
- **No chart library on the bare page**: bars are buttons. Week 2 uses the existing chart library.

### The benchmark datasets

`benchmarks/studio_data.py` makes both from a fixed seed (`python -m benchmarks.studio_data`); the
files are committed (315 KB and 757 KB). Hard: 31,000 rows, 1,000 exact duplicates, 4,888 nulls,
1,759 refunds, two currencies, 5,187 products, three date columns, null and misspelt regions
(`north`, `Nrth`, ` West`, `Wst`, `Estt`, `SOUTH`). Duplicates are counted like any other rows.

## Week 2: tile computation and four tile types (approved 16 Dec 2026, with Weeks 3 to 8)

### Built

All v1 measures (sum, average, count, distinct count, min, max, ratio of two measures, growth vs the
previous period), formats (currency, percent, integer, decimals, units) through one formatter, time grain
(year, quarter, month) with a time zone, dimension sort and top-N, KPI, bar, line and table tiles, and
refusals with a reason. Tests: `tests/studio/test_studio_tiles.py` (each measure against pandas on both
datasets, including nulls and refunds) and `src/studio/studio.test.tsx` (render snapshots).

### Choices the plan did not settle

- **Growth.** On a bar, line or table it compares each date group with the one before it on the main
  date, so the dimension must group the main date by year, quarter or month, in date order, with no
  top-N. On a number tile it needs a date range on the main date and compares it with the range of equal
  length just before it. A group with no previous group, a previous value of zero, or no value is "n/a"
  with that reason. Growth shows as a percent unless the spec sets another format.
- **Ratio** is the first measure over the second, each worked out over the same rows (not an average of
  row ratios). A zero or missing denominator is "n/a". A ratio of a ratio, or of a growth, is refused.
- **Time zone.** Dates in the data are read as UTC. The spec's time zone decides which day, month or year
  a row falls in and which day a date filter means. Default UTC.
- **Date groups** are named `2026`, `2026-Q1`, `2026-02`; rows with no date are group "Unknown".
- **Selecting on a line** filters the other tiles to that group in the grain being shown.
- **Table.** At most 500 rows, in the dimension's sort order, with a note giving the real count. A table
  takes a list of measures; other tiles take one.
- **Checks.** The breakdown check runs only for sum and count (a breakdown of averages or distinct counts
  does not add up) and is skipped when the rows were cut by top-N, the 500-row table limit or the
  1,000-row result limit. The "filtering does not add" check runs for sum, count and distinct count.
- **A fault in one tile** (including a bug) fails that tile with its reason; the others still show.
- **Currencies are not converted.** The hard dataset has USD and EUR rows; a sum of `amount` adds them as
  they are. Nothing refuses it yet; Week 9's Power BI comparison covers "both currencies".
- **Not built from the plan's examples:** a pie-style share of a non-additive measure is not refused
  because there is no pie or share yet (Weeks 10 and 11).

### Tooling added

`vitest` (dev dependency, exact version) for the plan's snapshot tests; `npm test` now runs in CI's
frontend job. Plotly needs a browser, so the bar and line tiles are snapshotted as the figure handed to
Plotly, and the chart component is replaced in those tests. `ChartPanel.tsx` gained one exported
component, `PlotFigure`, so Studio draws with the same chart library and theme as the workspace.
The page opens a saved dashboard with `?dashboard=<id>`.

## Week 3: filters, interactions, layout

- **Cross-filtering** follows `tests/studio/interaction_contract.json`, which the backend (`state.py`) and the
  frontend (`interactions.ts`) both run, so the two cannot drift. A click highlights its own tile and filters
  the others. Selections on different tiles combine with AND; values within one selection with OR.
  "Clear all" clears selections and filters and keeps the grain.
- **Filter bar.** Category filters apply to every tile. A date filter binds to tiles whose date
  (`Tile.date`, else the dashboard's `main_date`) is the filter's field; `Filter.applies_to` overrides.
- **Options endpoint (not in the plan's list):** `GET /dashboards/{id}/filters/{filter_id}/options` gives the
  values (up to 500, with `truncated`) or the min and max date, so the bar can offer real choices.
- **Empty state.** Every total query also counts matching rows (`matched`); zero shows "No data for this
  selection" with the active filters, instead of a zero.
- **Layout.** Drag and resize snap to the 12-column grid; the layout is saved on release and reverted if the
  save fails. The spec refuses overlaps and tiles past the right edge.
- **Shareable state.** The state is kept in the URL hash (`#s=`, base64url JSON).
- **Tests.** Test helpers now set `main_date`. Browser check on the demo dataset: Furniture filter gave
  $2,209,920 with chip and hash, a 2031 start gave the empty state, Clear all reset, a dragged tile saved.
