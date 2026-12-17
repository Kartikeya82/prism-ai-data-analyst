# Prism Studio, Week 10: calculations (Studio v2, L1)

Plan: `Implementation Plan Prism Studio.pdf`, "Week 10: Studio v2 - Calculations (L1)". Written beside
`docs/studio-decisions.md` (not edited, to avoid a clash with other work); move it there if wanted.
Built 17 Dec 2026 on branch `worktree-agent-a2e123faba68c94bf`; not pushed, not tagged.

## What was built

Seven new measure kinds. Each is a `Measure` with `op` and `of` (the plain measure it is worked out from):

| op | Shows | Needs |
|---|---|---|
| `yoy` | change against the same period a year earlier, as a percent | main date; by group a dimension grouping the main date |
| `mom` | change against the previous month, as a percent | the same; by group, month grain only |
| `previous_period` | the previous period's value of the base measure | the same |
| `ytd` | the base measure added up from 1 January of each year | sum or count base |
| `percent_of_total` | the group's share of a stated total | sum or count base; `total`: `all_rows` or `ignore_dimension` (required) |
| `running_total` | the base measure added up in order | sum or count base |
| `rank` | 1 for the highest; `ties`: `skip` (1, 1, 3) or `dense` (1, 1, 2) (required) | any plain base |

Files: `backend/studio/calculations.py` (new: pure functions on rows), `spec.py` (ops, `total`, `ties`,
refusals), `semantics.py` (SQL for the one-number forms and the coverage query; shaping), `runner.py`
(extra queries, method text, checks), `planner.py`, `invariants.py` (new checks and the pandas recount),
`powerbi/dax_map.py` and `tmdl.py`, `rules.py`, `orchestration/studio_tools.py` (the model's tool text).

### How it works

- **One SQL text on both engines.** Calculations are worked out in Python from the rows the query returns
  (as growth already was), so the SQL only asks for the base measure per group. Two small extra queries
  exist: months with data per date group (`COUNT(DISTINCT year*100 + month)`, for the "complete previous
  period" rule) and the total behind a share. Both use only `year`, `month`, `COUNT(DISTINCT)`, `CASE` and
  `COALESCE`, which `sql_subset.py` already allowed: **`sql_subset.py` is unchanged.** Every query a
  calculation can send is parsed against the supported set before a Spark run (`unsupported_on_spark`).
- **Complete previous period.** A comparison is "n/a" with the reason unless the previous group exists and
  has rows in every one of its months (12 for a year, 3 for a quarter). A month counts as present when at
  least one row falls in it. Example: "The previous year (2025) has data for 8 of its 12 months, so it
  cannot be compared." Missing previous group: "There is no data for the same month last year."
- **By group** the comparison is between date groups of the rows that pass the filters (as growth was), so a
  date filter that hides last year gives "n/a". **As one number** (a KPI tile) the date range on the main
  date names the period and Studio looks back outside it: a year earlier (`yoy`), a month earlier (`mom`),
  or a stretch of equal length (`previous_period`); `ytd` is 1 January of the range's end year to its end.
  Without a date range with a start and an end the tile is "n/a" saying so.
- **% of total.** `all_rows`: 100% is every row that passes the filters (the shares of a whole breakdown add
  to 100%). `ignore_dimension`: filters on the tile's own dimension are left out of the total (a region
  filter shows North's share of all regions). The total is its own query, so a top-N cut does not change it.
- **Running total.** By date: in date order whatever the sort; rows with no date are "n/a" ("no place in the
  order") and are not in the total. By a category: in the dimension's order, which must be sorted by value
  (a ranked dimension, a Pareto line). Refused otherwise.
- **Rank** ranks the groups shown; with a top-N the dimension must be sorted by value, highest first, or the
  ranks would be among the kept groups only (refused with that reason). Ties compare values rounded to 9
  decimals.
- **Formats.** `yoy`, `mom` and shares default to percent, `rank` to a whole number; `previous_period`, `ytd`
  and `running_total` look like their base measure. The spec's own format wins.
- **Levels.** `Spec` is checked as before. New checks: "Shares add up to 100%" (when every group is shown),
  "Shares are between 0% and 100%" (when no row is negative), "Running total ends at the total" (not for a
  date running total that has an Unknown group), "Ranks follow the tie rule". The pandas recount
  (`invariants.recount`) was extended to every new measure, by group and as one number, with its own
  period arithmetic (pandas `Period` and `DateOffset`, none of `calculations.py`): every new tile reaches
  **Verified** on both datasets while the file is under `PRISM_STUDIO_RECOUNT_MB`. A test breaks the
  running total on purpose and the level becomes "Check failed".

### Plain English (`rules.py`, no model)

"vs last year" / "year over year" / "compared to the previous period" / "month on month" / "year to date",
"share of amount by status" (with "ignoring the filters" for `ignore_dimension`), "cumulative amount by
month" or "running total of amount by status", "rank products by amount" (with "dense"). Each adds a measure
and a tile (a line, bar or table) to confirm like any patch; a question (a column word that means several
columns) or a sentence (no such column, no breakdown named) otherwise. "vs last year" no longer triggers the
"which date?" question. Eleven new known requests are in `benchmarks/studio_requests.py`
(`tests/studio/test_studio_ask.py`).

### Power BI export (`dax_map.py`; the numbers were NOT compared in Desktop)

| Measure | DAX |
|---|---|
| `yoy` | `SAMEPERIODLASTYEAR`, `DIVIDE(_now - _before, ABS(_before))`, blank without a date slicer or when a month of the earlier period has no rows |
| `mom` | `DATEADD(date, -1, MONTH)`, the same |
| `previous_period` | `DATEADD(date, -days, DAY)`, the same, giving the earlier value |
| `ytd` | `TOTALYTD(base, date)` |
| `percent_of_total` | `DIVIDE(base, CALCULATE(base, ALLSELECTED()))` or `ALL(column)` for `ignore_dimension` |
| `running_total` | `CALCULATE(base, FILTER(ALLSELECTED('Date'), date <= last date of the group))` |
| `rank` | `RANKX(ALLSELECTED(axis), base, , DESC, Skip or Dense)` |

`check()` blocks, with a listed reason: any comparison or year to date **by group** (Power BI's time
functions reach past the date filter that Studio keeps to, so the numbers would differ); a running total
over a category; a share, running total or rank over a dimension with a top-N (Power BI's top-N filter also
cuts the total); a share that ignores a date dimension; a rank or share shown over more than one
dimension (one DAX measure names one column). Measures no tile shows cannot block.

## Tests

`tests/studio/test_studio_calculations.py` (both datasets, expected values from pandas on the raw file):
running total ends at the total; shares sum to 100% and equal pandas; shares under filters; a share that
ignores its dimension; zero total gives "n/a"; ranks equal pandas `rank` for skip and dense; a made-up tie
case (1, 1, 3, 4 and 1, 1, 2, 3); year-on-year by month, by year, and a year with missing months (n/a
with "8 of its 12 months", also by quarter); month-on-month (and "group by month" at year grain); previous
period; each one-number form against pandas windows; a range with nothing before it; ten refusals; every
new tile `Verified`; a broken running total is `Check failed`.
`test_studio_calculations_spark.py`: every calculation tile equal on local Spark and DuckDB across six
states, and every query inside the Spark subset. `test_studio_calculations_powerbi.py`: the DAX of each
measure, formats, a schema-valid export, the blocks. `studio.test.tsx`: three render tests (percent, n/a
with its reason on hover, whole-number ranks) on the existing tiles; no frontend component changed.

## Differences from the plan

- `DIVIDE with ALL`: the all-rows share uses `ALLSELECTED()` (what the report's other filters leave), `ALL`
  only for `ignore_dimension`.
- Power BI export of comparisons is single-number only; running totals date-only (see above).
- The plan's "year to date" is `TOTALYTD` for one number; by group it is a running total that restarts each
  year over the rows the filters pass (a date filter starting mid-year starts the count there).

## Limits

- Completeness is measured in months, not days: a month with one row counts as present.
- A comparison by group cannot reach rows a date filter removes.
- A running total or rank over more than 1,000 groups (the row limit) is "n/a" with that reason.
- Rank ties compare values rounded to 9 decimals; Power BI compares exactly.
- A `previous_period` or `yoy` KPI shifts a leap day to 28 February.
- The DAX has not been opened in Power BI Desktop (another tester does that). Known risks to look at there:
  the Unknown (blank date) group of a running total, `ALLSELECTED()` under cross-filtering, and the
  `ISFILTERED` gate when the slicer is cleared.

## Needs the user's yes

1. **`total` and `ties` are required in the spec** (a share or rank without them is refused), so the spec
   always states what 100% is and how ties rank, as the plan asks. A default would be simpler to type but
   would not be "stated".
2. **Comparisons by group are kept to the filtered rows** (as growth is) instead of looking outside the
   date filter. Looking outside would need a second, unfiltered query per tile; the plan does not say.
3. **Running total over Unknown dates is "n/a"**, not a last step that makes it end at the whole total.
   The alternative cannot be reproduced in Power BI (its blank date has no position).
4. **The export blocks** by-group comparisons, category running totals and top-N shares/ranks (above)
   instead of exporting numbers that could differ. Widening this needs the Desktop comparison first.
5. **Month on month by month only**: at year or quarter grain the tile shows "n/a: group the dates by month"
   rather than refusing the spec (the grain can be switched on the page).
