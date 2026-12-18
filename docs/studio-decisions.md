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

## Week 4: checks, plan, runs, saving

- **Levels.** `Spec checked` (no check applies), `Query checked` (checks passed), `Verified` (checks passed
  and the independent recount agreed), `Check failed`. The recount (`invariants.recount`) works the tile out
  again in pandas from Prism's typed reading of the file, with none of the SQL path. It applies to every
  measure except growth, to category and date dimensions, and to filters on text columns and date ranges.
  Where it cannot apply (growth; a number or yes/no column used as a category, whose text could differ
  between the two readers; a file over `PRISM_STUDIO_RECOUNT_MB`, 200 by default; a database table or
  remote file) the tile is at most `Query checked`. A tile with no check is never `Verified`.
- **Checks added:** a count is not above the rows that pass; shares are between 0% and 100%. The share
  check exists and is tested, but no v1 tile is a share (there is no pie or share measure), so it runs on
  nothing yet.
- **Planner.** Total tiles under the same filters share one row; tiles grouping the same dimension (same
  grain, same filters, no top-N) share one query with a column per measure; identical SQL runs once. Each
  tile gets back what it would have had alone, re-sorted by its own rule. If a merged result is cut at the
  1,000-row limit, or a merged query fails, the tiles are asked one by one, so one bad tile cannot fail the
  others. A run reports `planned` (queries the plan needed) and `queries` (queries that ran).
- **Cache.** The key is dataset, data version, engine and the query text; the state is inside the query.
  256 results, in memory. A repeat run on unchanged data runs no queries.
- **Limits.** 4 queries at once on DuckDB, 2 on Spark (`PRISM_STUDIO_CONCURRENCY_DUCKDB` / `_SPARK`), 30 s
  per query (`PRISM_STUDIO_QUERY_SECONDS`). A timed-out query fails its tiles with a sentence; the engine
  call itself cannot be interrupted and finishes in the background (the sandbox stops it at 60 s).
- **Cancel** (`DELETE /runs/{id}`): queries that have not started are not started; one already in the
  engine finishes and its result is kept for the next run. The page debounces 300 ms, cancels the run
  before, ignores anything from a replaced run, and greys tiles that the newest run has not reached.
- **History and undo.** The last 50 saved versions of a spec, per dashboard. `PUT` and `POST /patch` both
  add an entry (a layout drag is a saved change); saving an identical spec adds none; a new change after an
  undo drops what could have been redone. `/patch` takes the whole new spec and a summary until Week 5
  adds the patch format.
- **Edit lock.** One window holds it; it checks in every 10 s and loses it after 30 s of silence. A second
  window is read-only with "Take over editing". A save, patch, undo, redo or remap from a window that does
  not hold a live lock is refused (409); when nobody holds it, any save is allowed. The lock guards
  against accidents between two windows of one person; there are no accounts.
- **Migrations.** `migrations.py` has the loop and an empty table (the current spec version is 1);
  the tests run it with a made-up version 0. A saved spec is migrated when opened and the result is saved.
- **Dataset events** (`GET /datasets/events`): the registry has no change hooks, so the stream compares
  what Prism holds every 2 s and sends `new_version`, `renamed` or `deleted`. "Use the newer version"
  accepts the data as it is now (`POST /remap` with no mapping).
- **Remapping.** A Broken dashboard lists each missing field and offers the data's new fields (`added`);
  the result is checked with the same rules as any saved spec, so a mapping onto a column of the wrong
  type is refused. Undo restores the Broken spec.
- **HowCalculated.** Each finished tile has a "How this is calculated" section: method in words (written
  by rule, no model), what the level means, each check that ran and its result, the query, engine and
  data version.
- **Not built:** the plan's "field remapping" for a column that changed type is offered like a missing
  one; a rename is not detected automatically, the person picks the new field.

## Week 5: plain-English edits

- **A patch is the only way a request changes a dashboard.** `patches.py`: `add`, `change` or `remove`
  on a tile, measure, dimension or filter, by id (at most 12 per patch). It is applied to a copy of the
  spec, and the copy is checked with the same rules as a saved spec; a patch that fails is refused whole.
  A new tile is placed under the others. `POST /dashboards/{id}/patch` now takes `{"patch": {"ops"}}` and
  applies it itself to the saved spec (the Week 4 form with a whole `spec` still works).
- **Three kinds of answer from `POST /dashboards/{id}/ask`:** a patch to confirm (with a plain summary such
  as "Adds 1 tile, 1 measure.", one sentence per operation, and any filter values to set), a question with
  choices, or a sentence saying why not. Asking never changes anything.
- **Rules first, the model second.** `rules.py` answers without a model call: chart type, add or remove a
  filter, rename or remove a tile, date grain, top N, "only X" / "exclude X" for a value that is in the data,
  and "this year" / "last year" on a named date. Everything else goes to the model through `complete()`
  (tier "light"), with the spec and the data's fields (types, example values or range) in the prompt.
- **One model tool, `propose_patch`.** The first design had one tool per kind of change; the model
  (gpt-oss-120b on Groq) made only the first call of several, so "add a KPI" added a measure and no tile.
  One tool whose argument is the list of operations fixed it. A patch that adds a measure or dimension no
  tile would show is refused with a sentence. A reply the provider rejects ("tool call validation failed")
  is shown as "The model's answer could not be used". Answers are cached in memory by spec and request.
- **Values that are filter state, not spec.** "Only North" and "this year" are dashboard state, so a proposal
  can carry `state.filters` as well as a patch (adding the filter if there is none). "Exclude X" sets the
  filter to every other value, plus Unknown when the column has gaps. Only for text columns whose values
  are all known (60 or fewer different values).
- **Questions, not guesses** (`ambiguity.py`, `rules._ask_first`): a word that is more than one column
  ("date" with three date columns), a value that is not in the data exactly ("only north": did you mean
  North?), "top" or "most" with no number (5, 10 or 20), "this year" with several date columns (which one;
  the main date is marked), and "excluding cancelled" when cancelled orders are marked in more than one way
  (on the hard data: a status value, or a negative amount). Each choice sends the whole request again with
  the word made exact, so the page keeps no conversation. Limit: a choice made for a part of a longer
  request (the cancellation question) sends only that part; the rest has to be asked again.
- **Negative amounts cannot be filtered out** (a filter keeps or drops values of a text column, not rows by
  sign), so that choice is answered with a sentence saying so.
- **The starter** (`starter.build`) is now 4 to 6 tiles from the profile: three totals (sum, rows, average of
  the most money-like number column), a monthly line on the main date, a bar by the category whose number
  of values is closest to four, and a top-10 table of a column with many values; a date filter and a
  category filter. `profile.py` supplies types, distinct counts, values and ranges with two small queries,
  kept per data version.
- **The known-answer set** is `benchmarks/studio_requests.py`: 46 different requests across both datasets (rules,
  questions, refusals and model-answered requests). The model's replies in it are hand-written tool calls,
  so the tests run the same offline and in CI; they check that rule-handled requests make no model call
  and that malformed or out-of-spec model output is refused and never applied.
- **Live smoke test** (16 Dec 2026, Groq, demo dataset): "add a KPI for the average discount" and "show
  units sold by product category as a bar chart" gave a measure and a tile each; "how profitable are we?"
  was answered with a sentence and no tool; "a table of revenue by region and product category" was refused
  because the model invented a setting a tile does not have.

## Week 6: HTML export and the 1 GB timings

- **Two modes.** `aggregated` (default) holds the numbers each tile shows and no rows; `include_data` adds
  the filtered rows as a table, up to `PRISM_STUDIO_EXPORT_MB` (default 50; over it the export is refused
  with the size). A dry run (`dry_run: true`) returns what the file would hold, its size and a warning,
  and the dialog shows it before the button downloads anything.
- **Views, not a live dashboard.** The file is static, so it carries one pre-computed run per value of
  each category filter (up to 20 values, 60 views), plus "all". Date filters, filters with more than 20
  values and grain changes are not offered, and the dialog says why. Include-data rows are a table only.
- **Offline.** Plotly is inlined from the installed `plotly` package; a test checks there are no
  references outside the bundle, and the file was opened from `file://` with the network switched off.
- **Same numbers as the screen.** Each view is produced by `runner.execute` (the path a person's run takes),
  and a test compares views with the live dashboard on both benchmark datasets.
- **1 GB timings** (`benchmarks/studio_timings.py`, 230 M rows, 20 CPUs, 15.7 GB RAM, DuckDB): profile 5.8 s,
  first run 5.1 s, repeat 0 s (cache), one category filter about 9.9 s median. Above `PRISM_STUDIO_RECOUNT_MB`
  (200) the pandas recount is skipped, so tiles read `Query checked` or `Spec checked`, not `Verified`.
  The 10 MB file gives `Verified` on every tile.

## Week 7: Studio on Spark

- **One query text for both engines.** Queries are never translated, so Studio's SQL is written once in
  the part both engines read the same way. Changes to the SQL, all result-identical on DuckDB: `FILTER (WHERE ..)`
  became `CASE WHEN .. THEN .. END` inside the aggregate; `strftime` and `CAST(.. AS VARCHAR)` became
  `year()`/`month()`/`quarter()` pieces and `CAST(.. AS STRING)` (Spark 4 refuses `VARCHAR` without a length;
  DuckDB accepts `STRING`); text ordering says `NULLS LAST`. `year`, `quarter` and `month` were added to
  `backend/engines/sql_subset.py` (the one change to the Stage 2 list); the tests below are the evidence they agree.
- **The profile's value lists** are one small query per column (four at a time) instead of one `UNION ALL`,
  which Spark may not run.
- **Choosing the engine.** A run request carries `engine`: `auto` (Prism's rule), `spark` or `duckdb`. `duckdb` is
  new in `strategy.pick` and exists for the switch; a file that only the cluster can read refuses it. The page
  has an Engine menu in its toolbar, held for this view only (not saved in the spec).
- **Whole dashboard, one engine.** Before a Spark run starts, every query it could send (each tile's, and its
  check queries) is parsed against the supported set. If any tile needs something outside it (a time zone other
  than UTC is the one in v1), the run is refused with the tile and the reason, and nothing runs: engines are
  never mixed. One snapshot: every tile carries the data version the run started with. Job limit is 2
  (`PRISM_STUDIO_CONCURRENCY_SPARK`).
- **Failure.** A Spark error or timeout is a Failed tile with the engine's reason. The page then offers Retry
  (the same run again) and "Switch dashboard to DuckDB", which reruns on DuckDB and shows "Results now come
  from duckdb, not spark-local: the dashboard was switched to a different engine". Nothing switches by itself.
- **Export** takes the same `engine` and the same refusal.
- **Remote path.** A dataset registered from the S3 store is routed to the Docker cluster by the existing
  strategy rule; Studio now passes the engine through, its profile and filter-list queries are inside the
  supported set, and the pandas recount skips `.s3` files (they have no local rows). Not run against the real
  cluster in this session (Docker was not running); the equivalence and refusal tests ran on local Spark.
- **Failure test.** "Killing the cluster mid-run" is simulated by making the engine raise; the real kill needs
  Docker.
- **Measured** (local Spark, 20 000-row and 30 000-row files): the equivalence run covers 5 states
  (plain, quarter, year, filtered, selected) of 17 tiles on both datasets, values and rows equal (floats to 1e-9,
  text, nulls and dates exactly).
- A Spark query's time limit is 120 s (`PRISM_STUDIO_SPARK_QUERY_SECONDS`), DuckDB's stays 30 s: the first Spark query of a session starts the JVM, which took over 30 s in the full run.

## Week 8: the Power BI export (model and report)

- **Pinned.** Power BI Desktop 2.161.732.0 (Microsoft Store, the version on this computer). Microsoft's schemas are
  copied into `backend/studio/powerbi/schemas/` (commit and versions in its README); they are the May 2026 set,
  older than the newest, so a newer Desktop still reads them. `jsonschema` is a new dependency (to check them).
- **`dax_map.py`.** A fixed table: sum, average, min, max, count (with a field: `COUNT`; rows: `COUNTROWS`),
  ratio `DIVIDE`, growth over a generated `Date` table. Differences from the plan's wording: distinct count is
  `DISTINCTCOUNTNOBLANK` (Studio does not count missing values; `DISTINCTCOUNT` does).
  Growth = the change against the previous period of the same length (`DATEADD` by the number of days selected), blank when
  either period is blank or the earlier is zero, like Studio's n/a.
- **Blocked, with every reason listed:** a time zone other than UTC; growth shown by group (only the single-number
  tile is exported); a date other than the main date (the model has one Date table); a first-N list in label order
  (top-N is a "top N by value" filter). Measures no tile shows are left out and cannot block.
- **`tmdl.py`.** `data` table (typed columns, measures with format strings, a Power Query partition over the Parquet
  file, a hidden "main date (day)" column), `Date` table (calendar of whole years; Year, Quarter and Month text
  columns named as Prism names them), one relationship, a `DataFolder` parameter. Lineage tags come from names, so the
  same dashboard writes the same files.
- **Deviation from the plan, needs the user's yes:** the plan says the Power Query step reads the Parquet file "by
  relative path". Power Query has no relative paths, so the project has a `DataFolder` parameter that the person sets
  once when Power BI asks (the README in the zip says how). Embedding the file in the query would remove the step but
  cannot hold a large file.
- **`pbir.py`.** One page 1280 wide; card, clustered bar, line and table visuals; slicers (dropdown for a category,
  between for the date) in a band above the tiles; positions scale the 12-column grid. Sorting is written into each
  visual (value then label, as Studio). Top-N is a visual filter whose values come from a ranked subquery.
  Cross-filtering is written for every pair of visuals: bars and lines filter every other tile (the clicked one only
  highlights, Power BI's own rule for the visual clicked), totals and tables filter nothing, a slicer filters the
  tiles its filter applies to, nothing filters a slicer. The schema's value for filtering is `DataFilter`
  (the first draft said `Filter`; the schema check caught it).
- **`package.py`.** Writes the zip, then checks every JSON file against its published schema and the TMDL files
  for structure before returning; a failure stops the export. The rows are Prism's typed reading of the file as
  Parquet (text as text, numbers as double, dates to the millisecond), at most `PRISM_STUDIO_POWERBI_MB` (200).
  S3-registered datasets are refused (the rows are not on this computer).
- **Not carried over (README in the zip):** a total over no rows is blank (Prism shows 0); a missing category is blank
  ("Unknown" in Prism); the grain switch and the filters chosen in the browser; the table tile's 500-row cut.
- **What is verified, and what is not.** The files pass Microsoft's schemas; the TMDL is checked for structure
  only; the DAX is not run. (Week 9 below ran both.)

## Week 9: checking the export in Power BI Desktop

- **Method.** `python -m tests.studio.powerbi.compare` (Windows, Desktop 2.161.732.0, refuses to start if Desktop is
  already open). For each of five dashboards (every measure, missing values, two currencies, refunds, top-N and
  sorting; clean and hard benchmark data) it exports through the API, sets `DataFolder`, opens the `.pbip`, finds
  Desktop's local engine port, refreshes through TOM, runs each tile's DAX through ADOMD under each state, compares
  with Studio's own query on DuckDB, takes a window screenshot, and closes Desktop. Results: `tests/studio/powerbi_results.md`.
  Result: 212 tile-state comparisons, 0 mismatches, 6 known differences (blank against 0 or "Unknown").
- **Found and fixed.**
  - Power BI compares text without regard to capitals ('North' = 'north'); Studio keeps them apart, so groups, filters
    and distinct counts differed on the hard data. The export is now **blocked** with a reason naming the field when a
    text field in use has values that differ only by capitals (`package.case_collisions`). Not converted silently.
  - A total of whole numbers showed `89,848.00` in Power BI against `89,848` in Studio: the format string now
    depends on whether the column is whole-number (`dax_map.format_string(..., integral)`).
  - A byte-order mark in `expressions.tmdl` makes Desktop report "Issues were found"; the files are written without one.
- **Not fixed (cosmetic, listed in the README):** cards abbreviate large numbers (1.31M); visual titles are small.
- **Limit of the check.** The numbers come from DAX that mirrors each state, not from clicking slicers in Desktop, and
  one Desktop version was used. Sorting, top-N and layout were read from screenshots.
- **Needs the user's yes:** the `DataFolder` parameter in place of the plan's "relative path"; `DISTINCTCOUNTNOBLANK`
  in place of `DISTINCTCOUNT`; the `jsonschema` dependency. `v1.7.0` is not tagged.

## Weeks 10 to 15 (Studio v2), 17-18 Dec 2026

Built by Sonnet builders in separate worktrees, one week at a time, each followed by an independent Opus review that
wrote tests and fixed what it found. The detail is in one file per week (`docs/studio-week10.md` to `studio-week15.md`)
and one per review (`docs/studio-review-week10-12.md`, `-week13.md`, `-week14-15.md`).

- **Week 10, calculations.** Seven measure kinds worked out in Python from base rows (`calculations.py`). The new
  charts accept base measures only, so a calculation on them is refused.
- **Weeks 11 and 12, charts.** Eleven intermediate kinds (stacked, 100% stacked, area, stacked area, combo, pie,
  donut, histogram, matrix, heatmap, scatter) and eight advanced ones (waterfall, funnel, treemap, small multiples,
  gauge, and the Studio-only box plot, bullet and sankey). Studio-only kinds block the Power BI export.
- **Week 13, pages.** Spec version 2: pages, hierarchies, drill-through, tooltip pages.
- **Weeks 14 and 15, linked tables.** Spec version 3: `tables` and `relationships`; fields are written
  `alias.column`. Many-to-one links only; a lookup with repeated keys is refused; unmatched rows show as "Unknown";
  filters flow from the lookup to the main table. Same SQL on DuckDB and local Spark (Spark needs Parquet files); the
  Power BI model has the tables, single-direction relationships and a calculated column with "Unknown".
- **Results.** Reviews fixed 19 (Weeks 10-12), 10 (Week 13) and 8 (Weeks 14-15) bugs. Power BI Desktop 2.161.851.0:
  14 dashboards, 538 comparisons, 0 mismatches, 17 known differences (`tests/studio/powerbi_results.md`). Full suite:
  1769 passed, 7 skipped, 3 deselected, 0 failed.
- **Fixed after merging (not by a builder).** `charts/common.py` called a measure formatter whose signature Week 10 had
  changed; the Week 13 review test hard-coded spec version 2.
- **Needs the user's yes (all unapproved; lists are in each week's file and review file).** Beyond the Week 9
  items: the scatter limit of 1,000 points; the SQL functions `md5` and `quantile_cont` on Spark; the widened join
  check in `sql_subset`; one-to-one links accepted; spec versions 2 and 3; Power BI exports now covering waterfall,
  funnel, treemap, small multiples; export blocked for text differing by trailing spaces or capitals, and when a saved
  column is gone; key-less lookup rows left out of the Power BI file; the quoted join name and the edited assertion in
  `test_studio_linked_engines.py`; refusing a spec whose linked field is named like a main column.
- **Known and not fixed.** Reloading `/studio?dataset=<id>` makes a new starter dashboard instead of reopening the
  last one. Remap does not re-check a renewed lookup link. A dashboard whose unused lookup dataset was deleted stays
  Broken. Chips show raw field names. Items in the review files. `v1.5.0` to `v1.8.0` are not tagged.
