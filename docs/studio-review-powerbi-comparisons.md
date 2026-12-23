# Independent review of the Power BI export of comparisons by date group and the histogram

Reviewed 23 Dec 2026 on the branch `review-pbi-comparisons`, started from the builder's
`worktree-agent-a7ca5bf515527f124` (tip 35bb88d, on main 28ed272). Not pushed, not tagged. The aim was to break the
change described in `docs/studio-powerbi-comparisons.md` (year on year, month on month, previous period and year to
date by date group; the histogram) and to fix the card bug the builder reported.

## Bugs found and fixed

1. **A card's comparison counted the earlier period's months from the Date table** (the reported bug). The Date table
   starts on 1 January of the data's first year, so when the earlier period started before that, the missing months
   were not expected and the card showed a number where Studio says n/a. Fixed in `dax_map._calculation`: the card's
   `_expected` is now worked out by calendar arithmetic, as Studio's `previous_range` and `months_between` do
   (`EDATE(MIN, -12)` to `EDATE(MAX, -12)` for `yoy`, `-1` for `mom`, `MIN - _days` to `MIN - 1` for
   `previous_period`; months = `(YEAR(_to) - YEAR(_from)) * 12 + MONTH(_to) - MONTH(_from) + 1`). Chosen over a Date
   table that starts a year earlier because a previous period longer than a year would still reach past it, and the
   slicer's range would change. In Desktop, dashboard 17 before the fix: **6 mismatches** (for example "10 Jan 2024 to
   20 Feb 2024": month on month Studio n/a, Power BI +108%; previous period Studio n/a, Power BI 21,479.73); after: 0.
   Tests: `test_the_cards_expected_months_are_studios_by_calendar_arithmetic` (24 ranges and ops against Studio's own
   functions), `test_the_cards_dax_counts_the_months_by_arithmetic_not_from_the_date_table`.
2. **Year on year and month on month of a sum or count when a period has rows but no value, or no rows.** Studio's
   sum and count are `COALESCE(..., 0)`, so such a period is 0 and the change is -100%; Power BI's `SUM` is blank and
   the measure gave blank. By group this is new with the change (a month whose amounts are all missing); on a card it
   was already there (a date range with no rows, for example after the last row). Fixed: for a sum or count base,
   `_now` is `COALESCE(base, 0)` in both branches (an earlier period with no value stays n/a in both, as Studio's
   "was zero"). In Desktop, dashboard 17 before: **2 mismatches** (`by_month`, 2024-05: Studio -100%, Power BI
   blank); after: 0, and the card "1 Jul 2025 to 30 Sep 2025 (after the last row)" matches at -100%. Test:
   `test_a_period_with_no_value_is_zero_for_a_sum_or_count_as_in_studio`.
3. **A histogram whose bins share a name.** Studio names a bin with 10 significant digits; bins narrower than that
   (values such as 1,234,567,890.1 to .9) all read "1,234,567,890 to 1,234,567,890". Opened in Desktop with the
   refusal bypassed, the model loads and Power BI groups the bars by the name: **3 bars (8,004, 10,025, 1,971) where
   Studio draws 11**. Now refused in `package.preflight` with the reason. Test:
   `test_bins_whose_names_are_the_same_block_the_export`.

## Found, not fixed

- **The one-number `growth` (change against the previous period) has the same blank-against-0 difference as bug 2**:
  a date range with no rows is -100% in Studio (`_change` of a COALESCEd 0) and blank in Power BI. It predates this
  change and `growth` was not part of it, so it was left; the fix would be the same `COALESCE`. Found by reading the
  code; no dashboard state has such a range for `growth`.
- **A table's Total row** in Power BI is outside any date group, so a comparison there takes the card's branch
  (blank with no date range, the range's number with one). Studio's table has no total. Not compared (as the builder
  noted).
- A previous period by group whose earlier group has rows but no value is 0 in Studio and blank in Power BI (the
  existing "a total over no rows" known difference; the harness counts it as one).
- The builder's known differences of the histogram stand: under a filter Power BI keeps the whole data's bins, and
  a bin with no rows is not drawn.

## What was verified

In Power BI Desktop 2.161.851.0 through `python -m tests.studio.powerbi.compare` (details in
`tests/studio/powerbi_results.md`, section "Review of the comparisons by date group"):

- **Dashboard 17 (new)**, on the clean data moved 366 days earlier (`compare.leap_file`: 1 Jan 2024 onwards, rows on
  29 February 2024; North's rows of May 2024 have no amount): cards of `yoy`, `mom`, `previous_period`, `ytd`; `yoy`
  by month and by quarter, `mom` by quarter (n/a by rule), `previous_period` by year and by quarter and month,
  `ytd` by year, quarter and month; 13 states: the reported card range moved to 2024, ranges starting in January
  and February of the first year, 29 Feb 2024 to 31 Mar 2024, February 2025 (the card's year-earlier period holds
  29 February), March 2024 (month on month back to a leap February), 15 Nov 2024 to 20 Feb 2025 (year to date across
  a year boundary), a range after the last row, a quarter with one region, a region with no amounts in one month,
  and a clicked region with a range. **106 match, 50 known differences, 0 mismatches.**
- **Dashboard 18 (new)**, on the linked data: `mom`, `previous_period`, `ytd`, `yoy` by month and quarter and a
  `mom` card, with a lookup-field filter, a click on a lookup bar with a date range, and a detail page of a segment
  (Consumer, and Unknown in a range) that holds comparisons. **16 match, 6 known differences, 0 mismatches.**
- Dashboards 15 and 16 (the builder's) after the fixes: 28 / 44 / 0 and 9 / 9 / 0, as before.
- **The full harness, all 18 dashboards, once, after the fixes** (match / known differences / mismatches): 1: 52/0/0,
  2: 46/6/0, 3: 36/0/0, 4: 36/0/0, 5: 36/0/0, 6: 64/0/2, 7: 40/0/0, 8: 18/3/0, 9: 52/4/0, 10: 30/0/0, 11: 18/1/0,
  12: 61/2/0, 13: 15/0/0, 14: 15/1/0, 15: 28/44/0, 16: 9/9/0, 17: 106/50/0, 18: 16/6/0. Dashboard 6's two were
  Studio's own queries (`cum`, `ranks_dense`, base state) hitting Studio's 30-second limit while Desktop loaded
  ("Studio did not finish the tile"), not a Power BI difference; rerun alone (`--only 6`): 66/0/0, as before.
- The "(Blank)" cards seen in Desktop on dashboard 9 ("Weeks 10-12 on the hard data", `k_yoy` and `k_ytd`) are
  expected: Desktop opens the report with no date range picked, and Studio shows **n/a** for both then ("A comparison
  needs two periods to compare: pick a date range on 'order_date'..." and "Year to date counts up to the end of a
  period..."). With the window 1 Jan to 31 Mar 2026 Studio shows 0.9% and 4,898, and Power BI matched both (the
  harness's "window" state; and 0.6% and 1,731 with the EUR slice clicked). The same holds for the cards of
  dashboard 17 in its screenshot. The "(Blank)" bar in "Share by status" is the rows with no status, "Unknown" in
  Studio (the export's known difference).
- Grain switching: each grain is its own tile here (year, quarter and month for every comparison); the export keeps the
  saved grain, as its README says, so a grain switched in Studio is not carried over (unchanged).
- Leap years: Power BI's `SAMEPERIODLASTYEAR` and `DATEADD` of February 2025 reach 29 February 2024 (the card of
  February 2025 and the month group 2025-02 match Studio).
- pytest (`tests/studio/test_studio_powerbi_comparisons_review.py`): the arithmetic above; dashboards 15 to 18 run in
  Studio in every state and their exports pass the pinned schemas; `growth` by year, quarter and month still refused;
  a comparison grouping a date other than the main date still refused (by Studio's spec rules); the heatmap still
  refused; histograms of one value, one whole value, negative values only, very skewed values, whole numbers stored
  as floats, tiny fractions and missing values: Studio's bins equal the export's and the bin column's DAX puts every
  value where Studio's query does; a bin literal reads back as its edge.

## Not verified

- Clicking slicers and bars in Desktop (the numbers are DAX run under the same filters, as for every dashboard).
- A detail page drilled from a date group (Studio's detail pages are opened on a category in these dashboards).
- The `growth` card item above was not run.

## Needs the user's yes

- Bug 2 changes what a card shows for a date range with no rows (blank before, -100% now, as Studio).
- The histogram refusal of bins that share a name (the alternative is more digits in the bin names, in Studio too).
- The builder's open items in `docs/studio-powerbi-comparisons.md` (its three changes to the asked-for design,
  whether to draw empty bins).
