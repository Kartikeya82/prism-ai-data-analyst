# Power BI export: comparisons by date group, and the histogram

Written 18 Dec 2026, on branch `worktree-agent-a7ca5bf515527f124`. Not pushed, not tagged. The export refused two
things that Studio shows; both now export.

## What changed

1. **Year on year, month on month, previous period and year to date shown by date group** (a bar, line or table
   by year, quarter or month) are exported. `dax_map.check()` no longer refuses them. **A growth (change against
   the previous period) by group is still refused**, as is everything else that was refused.
2. **The `histogram` tile** is exported: `pbir_charts.NOT_EXPORTABLE` no longer lists it.

Files: `backend/studio/powerbi/dax_map.py`, `pbir.py`, `pbir_charts.py`, `tmdl.py`, `package.py` (README text,
bins, preflight reasons), `backend/studio/charts/histogram.py` (`bin_label`, one line moved out of `shape`, so the
export words a bin exactly as Studio does). Tests: `tests/studio/test_studio_powerbi_comparisons.py` (new),
`test_studio_calculations_powerbi.py`, `test_studio_charts_powerbi.py`. Harness: `tests/studio/powerbi/`
(dashboards 15 and 16, a histogram comparison).

## Comparisons by group: the DAX

One measure serves a card and a grouped tile. The measure is `IF(<a Date year, quarter or month is in scope>,
<grouped branch>, <the card's expression, unchanged>)`; the scope test is
`ISINSCOPE('Date'[Year]) || ISINSCOPE('Date'[Quarter]) || ISINSCOPE('Date'[Month])`. The card branch (it looks
back outside the slicer range, gated by `ISFILTERED`) is the old text.

The grouped branch (`dax_map._grouped_calculation`), for `yoy`:

```
IF(ISEMPTY('data') || ISBLANK(MAX('Date'[Date])), BLANK(),
  VAR _selected = ALLSELECTED('Date'[Date])
  VAR _group    = CALCULATETABLE(VALUES('Date'[Date]), ALLEXCEPT('Date', 'Date'[Year], 'Date'[Quarter], 'Date'[Month]))
  VAR _now      = [total]
  VAR _before   = CALCULATE([total], SAMEPERIODLASTYEAR(_group), KEEPFILTERS(_selected))
  VAR _expected = CALCULATE(COUNTROWS(VALUES('Date'[Month])), SAMEPERIODLASTYEAR(_group))
  VAR _have     = CALCULATE(COUNTROWS(FILTER(VALUES('Date'[Month]), CALCULATE(COUNTROWS('data')) > 0)),
                            SAMEPERIODLASTYEAR(_group), KEEPFILTERS(_selected))
  RETURN IF(_have < _expected, BLANK(),
         IF(ISBLANK(_now) || ISBLANK(_before) || _before = 0, BLANK(), DIVIDE(_now - _before, ABS(_before)))))
```

| op | shift | result |
|---|---|---|
| `yoy` | `SAMEPERIODLASTYEAR(_group)` | the change, as above |
| `mom` | `DATEADD(_group, -1, MONTH)`; blank unless a month is in scope (Studio says "n/a: group by month") | the change |
| `previous_period` | `PARALLELPERIOD(_group, -_n, MONTH)`, `_n` = 1 (month), 3 (quarter) or 12 (year) by `ISINSCOPE` | `_before` |
| `ytd` | `DATESYTD('Date'[Date])` in the group's context | `CALCULATE([base], DATESYTD(...), KEEPFILTERS(_selected))` |

- The blank-date group (Unknown) is blank (`ISBLANK(MAX(Date))`), as Studio's n/a. A group with no rows that pass
  the filters is blank (`ISEMPTY('data')`), so Power BI does not draw a month Studio has no group for.
- Completeness (12 months for a year, 3 for a quarter, 1 for a month, counted from rows that pass the filters) is
  `_have < _expected`.

### Where this differs from the design that was asked for

- **`_selected` is a variable, not `KEEPFILTERS(ALLSELECTED('Date'))` inline.** Written inline, ALLSELECTED is
  worked out after the time function has replaced the slicer's date filter, so it selects every date and the
  slicer is ignored (found in Desktop: 40 mismatches on the first run, all in states with a date range; with the
  variable, 0). The variable is worked out first, in the report's own context, and `KEEPFILTERS(_selected)`
  keeps the earlier period inside the dates the slicers select. It is `ALLSELECTED('Date'[Date])` (the date
  column) rather than the whole table; both gave the same values when probed.
- **The group's dates are taken without the slicer** (`_group`, `ALLEXCEPT` keeping year, quarter and month).
  Without that a slicer that cuts the group (it starts on 15 March) would cut the period the group is shifted
  to, and Studio's "previous group" (the whole previous group among the filtered rows) would not match. The
  "window cutting March 2025 and March 2026" state tests it.
- **`PARALLELPERIOD` for `previous_period`**, not `DATEADD`, so a quarter or a year is moved whole.

## The histogram

Studio bins from the rows that pass the filters. Power BI cannot re-bin under a filter, so:

- `package.histogram_bins` cuts the bins **once, at export time, from every exported row**, with Studio's own
  `bin_edges` (Sturges' rule, a nice width, whole numbers no finer than 1, edges at multiples of the width) and
  Studio's own `bin_label` (`"50 to 100"`, thousands separators, 10 significant digits).
- The data table gets two **calculated columns** (`tmdl.data_table`, `dax_map.bin_columns`) named
  `<field> (bin)` (the label) and `<field> (bin start)` (the lower edge, a number). Each is a `SWITCH(TRUE(), _v >=
  edge, result, ...)` over the lower edges from the highest down, so a bin includes its lower edge and leaves out
  its upper one. The label column has `sortByColumn: '<field> (bin start)'`.
- The visual is a `clusteredColumnChart` with the label as `Category` (sorted ascending, so by the lower edge) and
  a model measure `<tile id> (histogram count)` = `COUNT('data'[field])` as `Y`. COUNT, not COUNTROWS: a row with
  no value is in no bin, and its blank label would otherwise be a "(Blank)" bar.
- Refused with a reason: a binned column with no values, or a dataset that already has a column called
  `<field> (bin)` or `<field> (bin start)`.

### Known differences (also in the export's README)

1. **Under a Power BI filter the bins keep the whole data's width; Studio re-bins the filtered rows.** With no
   filter they are the same bins with the same counts. Under a filter the counts per bin are Studio's counts of the
   same rows in the export's bins (the harness compares that), but they are not the bins Studio would draw.
2. **A bin with no rows is not drawn** in Power BI (its label exists in no row; "show items with no data" only
   adds values that exist in the column); Studio draws it with a count of 0. Matching it would need a table of the
   bins with a relationship, which was not built. (The comparisons list these as known differences.)
3. A group that Studio shows as "n/a" is a blank in Power BI, and Power BI leaves such a row out (an existing
   known difference for every measure).

## What was verified

All in Power BI Desktop 2.161.851.0 through `python -m tests.studio.powerbi.compare` (details and the table of
known differences in `tests/studio/powerbi_results.md`, "Comparisons by date group and a histogram"):

- Dashboard 15, clean data: yoy and mom by month, previous period by quarter and by month, year to date by month,
  yoy by year, a table of yoy and ytd by quarter, two histograms; 8 states (no filter, windows across two years, a
  window cutting months at both ends, one cutting March 2025 and March 2026, one region, two regions and a
  window): **28 match, 44 known differences, 0 mismatches.**
- Dashboard 16, hard data (undated rows, missing and negative amounts): 9 match, 9 known differences, 0 mismatches.
- Dashboard 6 (the cards, unchanged expressions): 66 match, 0 differences, as before. Dashboard 9 (hard data, cards of `yoy` and `ytd`): 52 match, 4 known differences, 0 mismatches, the same four as before.
- The loaded model has `SortByColumnID` set on both label columns (`$SYSTEM.TMSCHEMA_COLUMNS`); the report opens and
  draws the histograms; in
  `powerbi/shots/dashboard16.png` the bars are in the order of their lower edges (-400 to -300 first, 500 to 600
  last), not in text order.
- pytest: the DAX text, the schema check of the whole export, the bins equal Studio's own tile with no filter, the
  DAX of the bin columns read back and applied to the data gives Studio's counts, `growth` by group still refused,
  the README sentence.

## Not verified

- A table tile's **Total row** in Power BI is outside any date group, so a comparison there takes the card's
  expression (blank with no date range; with one, the number for that range). Studio's table has no total; the
  harness does not compare total rows.
- Clicking slicers and bars in Desktop; the numbers are DAX run under the same filters (as for every dashboard).
- Month on month at year or quarter grain, and `previous_period` by year, were not in a dashboard (the first
  gives blank by rule; the second is `PARALLELPERIOD(..., -12, MONTH)`).
- A comparison on a tile with a date **series** (two date groupings in one visual) is not possible in Studio
  (only bar, line and table tiles take these measures), so it does not arise.

## A limit found in the cards (not changed)

A card's `yoy`, `mom` and `previous_period` count the months of the earlier period from the generated Date table,
which starts on 1 January of the first year in the data. When the earlier period starts before that, the months
before it are not counted, so the card can show a number where Studio says "n/a, only some of its months have
data" (seen with a date range starting 15 Feb of the first year: Studio n/a, Power BI +107%). None of the existing
dashboards had such a range, so it was not seen before. The cards were left as they are, as asked.

**Fixed by the review of 23 Dec 2026** (`docs/studio-review-powerbi-comparisons.md`): the card counts the months by
calendar arithmetic; Power BI's dashboard 17 checks it.

## Needs the user's yes

- The three changes to the asked-for design above (the variable, `_group`, `PARALLELPERIOD`).
- Whether to build the bins table to draw empty bins, and whether to fix the cards' limit above.
