# Prism Studio Week 12: advanced charts

Built 17 Dec 2026 on the branch `worktree-agent-a3480e00bba3e6f29`, from main's merge commit `b1a0b67`. Not
pushed, not tagged.

## What was built

New tile kinds: `waterfall`, `funnel`, `treemap`, `small_multiples`, `gauge`, `box_plot`, `bullet`,
`sankey`. New tile fields: `periods` (waterfall: exactly two, each `{label?, start, end}`), `stages`
(funnel: values of the dimension, in order), `target` (gauge, bullet: a fixed number above zero), and
`studio_only` (set by the spec for `box_plot`, `bullet`, `sankey`; refused as true on any other kind).

Backend: one module per chart in `backend/studio/charts/` (`waterfall`, `funnel`, `treemap`,
`small_multiples`, `gauge`, `box_plot`, `bullet`, `sankey`), each with its spec rules and data shaping;
`checks.py` got the independent checks. `backend/studio/chart_rules.py` has the plain-English "add a ..."
rules, `benchmarks/studio_requests.py` about 17 new known requests, `orchestration/studio_tools.py` the
model tool text.

| Chart | What it shows | Refused when |
|---|---|---|
| Waterfall | One step per group: its value in period two minus period one; a start bar (period one total) and an end bar (period two total) | not exactly two periods, periods overlap, a non-additive measure, a date-grouped dimension, a dimension with a `top`, more than 30 steps |
| Funnel | The measure for each declared stage, with each stage's share of the first and of the previous | fewer than two stages, repeated or empty stages, a date-grouped dimension |
| Treemap | One rectangle per group; beyond 30 groups the rest are grouped as "Other" (its value is the sum of the groups it holds) | a non-additive measure, a negative or missing part, parts that add to zero, more than the engine's 1,000-group cut |
| Small multiples | One small chart per value of a second dimension (`series`), all on one scale; lines when the dimension is a date grain, bars otherwise | more than 12 panels (refused, not cut) |
| Gauge | One value against a fixed target or a second measure; the dial runs from `min(0, actual)` to `1.25 x max(actual, target)` | a target of zero or below, or missing |
| Box plot (Studio only) | Min, quartiles, median, max and mean of a numeric column per group | more than 12 boxes |
| Bullet (Studio only) | A value against a target per group | as the gauge |
| Sankey (Studio only) | Flow between two dimensions | more than 12 nodes on a side, a negative flow, a non-additive measure |

One SQL text runs on DuckDB and Spark for every chart. The box plot's quartiles use
`percentile_cont(p) WITHIN GROUP (ORDER BY x)`, written as `quantile_cont` in Studio's subset (see
"Needs the user's yes"). Both engines interpolate linearly, and the Spark test checks they return the same
quartiles.

Checks: waterfall steps add up from the start to the end; the start and end match a separate query per
period; the funnel's stage values match a separate query; the treemap's parts add to the whole and "Other"
equals the sum of its groups; the gauge's value is recounted; the box plot's quartiles are recounted with
numpy. Small multiples and the Sankey use the grid recount and breakdown checks; the bullet takes the same
path as the combo chart.

### Power BI export

`backend/studio/powerbi/pbir_charts.py`: waterfall (`waterfallChart`), funnel, treemap and gauge are
written as visuals; a waterfall's change per group and a gauge's fixed target are DAX measures added to the
model (`tile_measures` in `dax_map.py`, written by `tmdl.py`). Box plot, bullet and Sankey are Studio only:
the export leaves them out, lists them in the zip's README ("Left out of this report") and in the dry-run
answer (`left_out`), which the export dialog shows. Small multiples are blocked with a reason (see below).

### Frontend

`frontend/src/studio/advancedFigures.ts` (Plotly figures, snapshot-tested), `chartFigures.ts` (`figureFor`),
`types.ts`, `components/ChartPanel.tsx` (figures may name a theme colour as `var(--name)`, and every axis of
a multi-panel figure is styled), `ExportDialog.tsx` (the left-out list).

The app bundles Plotly's cartesian build, which has no waterfall, funnel, treemap, indicator or Sankey
trace. So the app draws them from what it has: a waterfall is floating bars (`base`), a funnel centred
horizontal bars, a treemap squarified rectangles drawn as shapes, a gauge a half ring (a pie), a Sankey
ribbons drawn as path shapes. The offline HTML file carries the full Plotly library, so it uses the native
waterfall, funnel, treemap, indicator and Sankey traces. Both draw the same numbers from the backend. The
figures were drawn in a real browser (headless Edge): the app's figures, with the theme colours looked up by
a copy of `ChartPanel`'s code, on the real cartesian Plotly bundle; and a real export of a dashboard of all
eight charts on the clean data. The screenshots were checked by eye (not kept in the repository). The hard
data's export was not drawn in a browser.

## Tests

- `tests/studio/test_studio_advanced_spec.py`: the spec refusals (no data, no server).
- `tests/studio/test_studio_advanced_charts.py`: every chart against pandas and numpy on both datasets.
- `tests/studio/test_studio_advanced_spark.py`: DuckDB and Spark agree on every chart, including the
  quartiles, and every query stays inside the allowed subset.
- `tests/studio/test_studio_advanced_powerbi.py`: the export validates against the pinned schemas, the roles
  and measures, left-out charts, blocked reasons.
- `tests/studio/test_studio_advanced_export.py`: the HTML file keeps each chart's numbers and has a drawing.
- `frontend/src/studio/studio.test.tsx`: a snapshot per chart, the waterfall's running level, the treemap's
  areas, small multiples' shared scale, the gauge's ring, the Sankey's ribbons.

## What is not verified

Power BI Desktop was not run (a separate tester owns that). Not verified:

- The role names in each visual's `queryState`: the pinned schema leaves them open. They are
  `Category`/`Y` (waterfall, funnel), `Group`/`Values` (treemap), `Y`/`TargetValue` (gauge), from memory.
- That Desktop opens a waterfall, funnel, treemap or gauge written this way, and what it draws.
- The small-multiples well's name (`SMALL_MULTIPLES_ROLE` in `pbir_charts.py` is `None`, so the export of a
  small multiples tile is blocked until it is set).
- The property names inside the conditional-format objects (`backColor`, `dataBars`, `columnFormatting`,
  `selector.metadata`) that the Week 11 builder left unverified: Microsoft's schema leaves an object's
  properties open, so it cannot confirm them. The query-expression parts of them (Conditional, FillRule,
  Comparison, And) do validate against the pinned `QueryExpressionContainer`, and a test checks that.
- The browser drawings were checked in headless Edge only, not in the app's own page (no server was
  started for it), and the new tiles were not clicked through in the Studio UI.

## Needs the user's yes

Each of these is the most conservative reading of a point the plan leaves open, or goes beyond it.

1. **`quantile_cont` is added to the Spark-allowed functions** (`backend/engines/sql_subset.py`), for the box
   plot. Without it a box plot would need a second query path. Equality of the two engines is tested.
2. **Limits I chose**: a waterfall shows at most 30 steps; small multiples at most 12 panels (refused, as
   the brief says); a box plot at most 12 boxes; a Sankey at most 12 nodes a side.
3. **Treemap reading**: at most 30 named rectangles plus "Other" (31 in all), refused above the engine's
   1,000-group cut, so a column like `product` in the hard data (5,187 values) shows n/a with the reason.
4. **Waterfall**: periods are declared on the tile (the plan does not say how); the dimension is a category
   with no `top`; a date filter on the same column narrows both periods; its Power BI export works only
   when the tile's date column is the dashboard's main date.
5. **Funnel**: stages are values of a category dimension, in the order given; they may widen, and the tile
   then says so instead of refusing. A stage named "Unknown" blocks the Power BI export (Studio's Unknown
   group and a real value of that name cannot be told apart there).
6. **Gauge and bullet**: the target is a number above zero or a second measure. The dial runs to 1.25 times
   the larger of the value and the target, and starts at zero (or at the value when it is negative).
7. **Box plot**: the whiskers are the lowest and highest values; there is no outlier rule. (Tukey's 1.5 IQR
   whiskers with outlier points would need the rows, not an aggregate.)
8. **Studio only**: `studio_only` is set by the spec for the box plot, bullet and Sankey and refused as
   true elsewhere. The Power BI export drops those tiles and their places, and says so in the README, the
   dry-run answer (`left_out`, a new key) and the export dialog.
9. **Small multiples in Power BI are blocked** until the small-multiples well's name is confirmed in Desktop
   (one constant to set). The schema allows any role name, so this cannot be settled from the schemas.
10. **Power BI differences**: the waterfall shows the change per group and Power BI's own total bar, not
    Studio's start and end bars; the funnel and treemap are sorted by value; the treemap has no "Other".
    The README's known-limits list says this.
11. **Role names and conditional-format property names** (above) are unverified: Desktop must open an
    export before they are trusted.
12. **App versus file drawing**: the app draws the five charts without native Plotly traces from bars,
    pies and shapes; the file uses the native traces. Using the native traces in the app means bundling
    more of Plotly (`plotly.js` 4.3.1 is already in `node_modules` as an unlisted peer of `react-plotly.js`,
    but is not in `package.json`), which makes the app's bundle larger and changes a dependency: not done.
13. **The new kinds are not click-selectable** (cross-filtering by clicking a rectangle or a ribbon), which
    the plan does not ask for.
14. **Small shared-code changes**: `common.grid` gained a `unit` argument (for the refusal wording), the
    Power BI dry-run answer a `left_out` key, `ChartPanel.styled` a `var(--name)` colour lookup and styling
    for extra axes.
