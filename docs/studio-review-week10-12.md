# Independent review of Studio Weeks 10-12

Reviewed 17 Dec 2026 on the branch `worktree-agent-a5509eec39005a4bd` (worktree
`.claude/worktrees/agent-a5509eec39005a4bd`), brought up to main's `2234546` (Merge Studio Week 12). Not pushed, not
tagged. The aim was to break Weeks 10 (calculations), 11 (intermediate charts, conditional formatting) and 12
(advanced charts), not to confirm them.

## What was done

- Read `calculations.py`, `charts/*`, `chart_rules.py`, `rules.py`, the spec rules, `invariants.py`,
  `powerbi/dax_map.py`, `powerbi/pbir_charts.py` and the seams (`runner.py`, `planner.py`, `semantics.py`,
  `orchestration/studio_tools.py`) looking for wrong numbers, wrong checks and crashes.
- Probed through `POST /api/studio` on both benchmark datasets: every Week 10-12 tile over 7 filter and selection
  states, three time zones (UTC, Asia/Kolkata, America/Los_Angeles), empty selections, and the HTML export
  (aggregated and include-data) of every new chart. After the fixes every tile was Verified, apart from one-number
  comparisons with no date range (n/a by design).
- Sent 60 plain-English requests per dataset through the edit endpoint with the model switched off (so only the
  rules answer), before and after the fixes.
- Opened every export in Power BI Desktop 2.161.851.0 through `python -m tests.studio.powerbi.compare`, extended to
  four new dashboards (6-9) that cover the new measures, every exportable Week 11 and 12 chart and conditional
  formatting, on both datasets (`tests/studio/powerbi_results.md`).

## Bugs found and fixed

Each has a test that failed before its fix and passes after it.

| # | Bug | Fix | Test |
|---|---|---|---|
| A | A running total by month shown newest first failed its own "Running total ends at the total" check (clean data): the check took the last row shown, which is the oldest month | the check orders the rows by label first; with undated rows (Unknown) it does not apply | `test_studio_week10_11_review.py` |
| B | A running total by date, newest first with a top N, kept the last N months and started the running total at the first of them; the recount disagreed | refused by the spec, with the reason | same |
| C | A rank on a table whose top N is chosen by another measure ranked among the N only (rank 4 for a product that is 16th) | refused by the spec | same |
| D | A running total over a category ordered by another measure: the recount disagreed | refused by the spec | same |
| E | A rank or running total cut at the engine's 1,000-row limit (hard data, `product`) showed "Check failed": the recount ran over all groups | the recount skips ytd, running totals and ranks when the engine cut the rows (`engine_cut`) | same |
| F | A table naming its single column in `measure` (not `measures`) had its formatting rules refused, or never drawn | `charts/formatting.py` uses `tile.measure_ids` | same |
| G | A server error (StopIteration) for calculation requests on a column with no measure yet ("running total of quantity by month") | `rules._what` also looks in the measures being added | `test_studio_week10_11_review_requests.py` |
| H | "histogram of region" and "share by order_date" said the column does not exist | a new `ambiguity.no_column` says it exists but is the wrong type | same |
| I | "average amount" in a rank, yoy or running-total request was read as a sum | `rules._base_measure` picks the average when the text says average, avg or mean | same |
| J | "Rank Products By Amount" (capitals) was not understood | the split on " by " ignores case | same |
| K | A funnel stage "north" was replaced by "North" on the hard data, which has both | the exact spelling wins | same |
| L | A histogram of a 0-1 rate was binned by 1 (two bins): whole-number bins were chosen from the minimum and maximum only | the first query counts values with a fraction and bins by 1 only when there are none | `test_studio_week10_11_review.py` |
| M | Power BI: a stacked bar was exported as `stackedColumnChart`, which is not a visual type; Desktop showed "To see this custom visual, add it" | `columnChart` (Power BI's stacked column chart) | `test_studio_week10_11_review_powerbi.py`, `test_studio_charts_powerbi.py` |
| N | Power BI: conditional colours (scale and thresholds) drew nothing in Desktop | the `backColor` selector gains `data: [{dataViewWildcard: {matchingOption: 1}}]` (per cell) | `test_studio_week10_11_review_powerbi.py` |
| O | Power BI: a running total by month carried the last total on into months with no rows (2026-07 to the Date table's end) | the measure is blank where the data has no rows (`ISEMPTY`) | same |
| P | Power BI: a running total counted the rows with no date in every month (hard data: 2,634 against Studio's 1,690 for 2025-01; 944 rows have no date): the Date table's blank row sorts before every date in DAX | `NOT ISBLANK` on the date in the running total's filter | same |
| Q | Month-on-month and year-on-year over a whole month compared with a clipped month: February 2026 with 1-28 January, April with 1-30 March. DAX (`DATEADD`, `SAMEPERIODLASTYEAR`) takes the whole month, so Power BI disagreed | when the range ends on a month's last day, the previous range ends on its month's last day too; the recount does the same | same |
| R | A tiny negative share showed as "-0.0%"; Power BI shows "0.0%" | a value that rounds to zero loses its minus sign (`formats._fixed`) | same |
| S | Harness only: a KPI's year-to-date display was compared with the wrong format string (the base measure's format was not passed) | `compare.py` passes it, as the export does | Desktop run |

Existing tests changed because they asserted the old, wrong output: the conditional-format selector
(`test_studio_advanced_powerbi.py`, `test_studio_charts_powerbi.py`), the running-total DAX
(`test_studio_calculations_powerbi.py`), the stacked bar's visual type (`test_studio_charts_powerbi.py`), and the
small-multiples blocked reason (now tested with the well name switched off).

## Bugs found and not fixed

- A data bar for a value of 0 in a column with negative values is drawn as half a bar (the bar's zero is the middle
  of the range). Cosmetic; the rule is the same in Power BI.
- A treemap's "Other" can share its label with a real group called "Other". Rare; it needs a naming rule.
- The combo chart is shaped like a table, so it is cut at 500 groups; a combo of more groups than that has no
  "cut" note of its own.
- Rule messages that refuse a chart say "a change over time" for any calculation, also for a rank or a share.
- A one-number comparison under a cross-filter on a month of the main date says "has data for 0 of N months".
- "running total ... sorted newest first" and "share ... as a pie" get a "no column matches" message instead of a
  clearer one. Conditional-formatting requests and "top 3 products ranked by amount" have no rule and go to the
  model.
- Not checked against Desktop: a currency value that rounds to zero keeps its minus sign in Studio ("-$0.00");
  .NET formatting would show "$0.00". No dashboard produced one.

## Power BI Desktop

See `tests/studio/powerbi_results.md`, "Weeks 10-12". Desktop updated itself from 2.161.732.0 to 2.161.851.0
before this run, so dashboards 1-5 were re-run on the new version too. Final run of all nine dashboards: 395
tile-state comparisons, 0 mismatches, 13 known differences (6 from Week 9; 3 treemaps with no "Other" in Power BI;
2 running totals where Studio's Unknown month has no value and Power BI has no such group; 2 waterfalls whose
periods lie outside the date filter, empty in Studio and zero steps in Power BI). Before the fixes dashboard 6 had
4 mismatches (bugs O, Q, R) and dashboard 9 had 4 (bugs P, S).

Role names confirmed in Desktop 2.161.851.0's own visual capabilities (read from the files it installs) and by
the drawn report:

| Visual | Roles |
|---|---|
| waterfall | Category, Y, Breakdown, Tooltips |
| treemap | Group, Details, Values, Gradient |
| gauge | Y, MinValue, MaxValue, TargetValue |
| column and line charts | Category, Series, X, Y, Y2, Gradient, Tooltips, Rows (the small-multiples well) |
| matrix | Rows, Columns, Values |
| funnel | not found in the installed files; the funnel drew correctly with Category and Y |

All roles Studio writes were right. The small-multiples well is `Rows`, so `SMALL_MULTIPLES_ROLE` is now set and
small multiples export (lines by month per region in four panels, and bars per region, drawn as expected). The
conditional-format names (`values.backColor`, `values.dataBars`, `columnFormatting`, `selector.metadata`) are
right, but the colours only drew once the selector named each cell (bug N).

## Tests run (17 Dec 2026, at the review's last code commit)

| Run | Result |
|---|---|
| `tests/studio` without the four Spark files | 576 passed, 2 skipped (data-specific skips), 0 failed |
| The four Spark files (`test_studio_spark`, `_calculations_spark`, `_charts_spark`, `_advanced_spark`) | 50 passed |
| Power BI Desktop harness, all nine dashboards | 395 comparisons: 0 mismatches, 13 known differences |
| Frontend (`tsc -p tsconfig.app.json`, `eslint src`, `vitest run`), earlier in the review; no frontend file changed since | exit 0, exit 0, 99 tests in 6 files passed |

The whole-repository suite was not run (by the brief).

## What could not be verified

- Nobody clicked through the new tiles in Desktop or in the Studio UI; Desktop's drawing was checked from
  screenshots, its numbers through DAX that mirrors each state.
- The HTML exports were checked by their content (every tile there, none failed), not opened in a browser.
- The Spark cluster path (Docker) was not run; the local Spark tests were.
- The funnel's role names were not found in Desktop's files (only seen to work).

## Needs the user's yes

1. **Whole-month comparisons**: a month-on-month or year-on-year comparison over a range that ends on a month's
   last day compares with the whole of the previous month (February with all of January), as Power BI does.
2. **New refusals**: a running total of the last N periods only; a running total in the order of another measure;
   a rank of the top N chosen by another measure. Each could instead be computed over all groups and then cut, which
   changes what the tile means.
3. **The row-cut recount**: a ytd, running total or rank cut at the engine's 1,000-row limit is checked by the
   query checks only, not the pandas recount.
4. **Small multiples now export** to Power BI (well `Rows`), which Week 12 had blocked until confirmed.
5. **No minus zero**: a value that rounds to zero is shown without a sign (not yet for currency, see above).
6. **Stacked bars export as `columnChart`**, Power BI's stacked column chart.
