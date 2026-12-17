# Prism Studio Week 11: intermediate charts

Built 17 Dec 2026 on the branch `worktree-agent-a162337918fc9055b`. Not pushed, not tagged.

## What was built

New tile kinds: `stacked_bar`, `stacked_bar_100`, `area`, `stacked_area`, `combo`, `pie`, `donut`,
`histogram`, `matrix`, `heatmap`, `scatter`. New tile fields: `series` (a second dimension id), `field`
(the histogram column), `rules` (conditional formatting).

Backend: `backend/studio/charts/` (one module per chart: `stacked`, `area`, `combo`, `pie`, `histogram`,
`matrix`, `scatter`; plus `common`, `formatting`, `checks`). Each module holds the spec rules and the data
shaping. `backend/studio/chart_rules.py` holds the plain-English "add a ..." rules. The shared files
(`spec.py`, `semantics.py`, `planner.py`, `runner.py`, `state.py`, `rules.py`, `ask.py`, `compat.py`,
`remap.py`, `export_html.py`, `powerbi/dax_map.py`, `powerbi/pbir.py`) got small additive hooks only.
`backend/studio/powerbi/pbir_charts.py` holds the Power BI roles, conditional-format objects and blocked
reasons.

Frontend: `chartFigures.ts` (Plotly figures per chart, same theme as `figures.ts`), `cellStyle.ts`,
`tiles/MatrixTile.tsx`; `ChartTile`, `TableTile`, `Canvas`, `types.ts` extended; HTML export script draws
the new charts and styles offline.

Rules (all refuse with a reason at save time):

- Stacked charts need an additive measure (sum or count). The new charts refuse growth measures.
- A stack or matrix has at most 8 series; a matrix or heatmap at most 24 columns.
- A pie or donut is at most 8 slices and refuses negative parts.
- A histogram bins by Sturges' rule, rounded up to a nice width (1, 2, 2.5, 5, 10 times a power of ten);
  whole-number columns are never binned finer than 1. Bins start at a multiple of the width and include
  their lower edge. The width is shown on the axis.
- A scatter has one point per group of a dimension and needs two measures.
- A dimension `top` on a two-way chart is applied in two steps (top groups first, then the two-way
  query limited to them), so it stays inside the engine's 1,000-row cut. The tile says so.
- Conditional formatting (threshold, colour scale, data bars) is worked out in the backend per cell and
  sent as styles. The first matching threshold wins.

One SQL text runs on DuckDB and Spark. `md5` was added to the allowed functions for the scatter sample.

Checks: every new chart has an independent pandas recount (grid, points, bins), plus the usual
breakdown and total checks; a pie checks its shares.

Power BI: stacked bar, 100% stacked, area, stacked area, combo, pie, donut, matrix and scatter export.
Blocked with a reason: histogram, heatmap, a colour scale plus threshold rules on one column, two scales
on one column, and a series grouping a date other than the main date.

Benchmarks: `benchmarks/studio_requests.py` no longer expects a refusal for the pie request. Pie is built;
the old refusal case became an invalid pie ("how does revenue split, as a pie?"), and new rule-handled
requests were added for each chart and their refusals.

## Tests

- `tests/studio/test_studio_charts.py`: shaping against hand-computed pandas on both benchmark datasets,
  refusals with reasons, formatting, selections, the HTML export.
- `tests/studio/test_studio_charts_powerbi.py`: schema validation, roles, blocked reasons.
- `tests/studio/test_studio_charts_spark.py`: DuckDB and Spark give the same values.
- Frontend: render snapshots of the Plotly figure per chart in `frontend/src/studio/studio.test.tsx`.

## Differences from the plan

- The scatter limit is 1,000 points, not 5,000, because the engines cut a result at 1,000 rows. Above
  that the points are the first 1,000 groups in `md5(label)` order (the same on both engines), with a note.
- Area, pie, donut and combo reuse the existing grouped SQL, so they are not separate queries.
- The stacked, area, combo and scatter charts map to Power BI's column-type visuals (Studio draws
  vertical bars); the older `bar` kind maps to a horizontal bar. This difference was already there.

## Limits

- A scatter in Power BI shows every group; Studio shows a sample above 1,000.
- A pie of more than 8 slices is refused at save time when the dimension's `top` is above 8, or by the
  profile check in the ask box; otherwise it shows n/a at run time with the way out.
- `black` reformatted a few existing lines in the files touched.

## Needs the user's yes

1. Scatter limit of 1,000 points instead of 5,000 (the engine cut), sampled by `md5` order.
2. `md5` added to the functions allowed on Spark (`backend/engines/sql_subset.py`).
3. Conditional-format objects in the Power BI export (`Conditional` cases, `FillRule` linearGradient2,
   `columnFormatting` data bars) were written from the PBIR format as I know it. Microsoft's schema
   leaves them open, so the schema check cannot verify them, and they were not opened in Power BI
   Desktop. They need a Desktop check before they are trusted.
4. The column-type Power BI visuals for the new charts (see above).
5. Histogram and heatmap are not exported to Power BI.
6. A small additive change to `PlotFigure` in `frontend/src/components/ChartPanel.tsx` so a pie slice can
   be picked (it falls back to the slice label).
7. The caps: 8 series, 24 matrix columns, 8 pie slices, and growth measures refused on the new charts.
