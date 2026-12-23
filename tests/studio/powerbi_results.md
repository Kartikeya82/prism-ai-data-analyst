# Power BI results (Weeks 9-15)

Power BI Desktop 2.161.851.0; checked 23 Dec 2026 by `python -m tests.studio.powerbi.compare`. Each tile's numbers are the exported model's own measures, run in Power BI Desktop under the same filters and selections as Studio (see the script for how a state becomes a query), compared with Studio's tile: values to 1e-9, group by group, the ranking of groups, and each total's display text against DAX `FORMAT` with the exported format string.

## 1. Every measure

52 match, 0 known differences, 0 mismatches. Screenshot: `powerbi/shots/dashboard1.png`.

## 2. Missing values

46 match, 6 known differences, 0 mismatches. Screenshot: `powerbi/shots/dashboard2.png`.

| State | Tile | Result | Detail |
|---|---|---|---|
| base | grid | known difference | Unknown: 0 in Studio, blank in Power BI |
| unknown status | k_statuses | known difference | no rows: Studio shows 0, Power BI shows blank |
| unknown status | grid | known difference | Unknown: 0 in Studio, blank in Power BI |
| completed or unknown, in a window | grid | known difference | Unknown: 0 in Studio, blank in Power BI |
| selection | k_statuses | known difference | no rows: Studio shows 0, Power BI shows blank |
| selection | grid | known difference | Unknown: 0 in Studio, blank in Power BI |

## 3. Two currencies

36 match, 0 known differences, 0 mismatches. Screenshot: `powerbi/shots/dashboard3.png`.

## 4. Refunds

36 match, 0 known differences, 0 mismatches. Screenshot: `powerbi/shots/dashboard4.png`.

## 5. Top N and sorting

36 match, 0 known differences, 0 mismatches. Screenshot: `powerbi/shots/dashboard5.png`.

# Weeks 10-12: calculations, intermediate and advanced charts

Added by the review of Weeks 10-12 (`docs/studio-review-week10-12.md`). Charts are compared value by value: each (group, series) cell of a stack, matrix or small multiples, each point of a scatter, each step and the start and end of a waterfall, each funnel stage, each treemap rectangle (Studio's 'Other' against the sum of the groups it holds), a gauge's value and target. How the report draws them (roles, conditional formatting, small multiples) is seen in the screenshots.

Role names, from Desktop 2.161.851.0's own visual capabilities and the drawn report: waterfall Category, Y; treemap Group, Values; gauge Y, TargetValue; column and line charts Category, Series, Y, Y2 and Rows (the small-multiples well); matrix Rows, Columns, Values; funnel Category, Y (seen to draw; not found in the installed files). Conditional formatting: `values.backColor` and `values.dataBars` with `selector.metadata` draw, but a colour only once its selector also names every cell (`dataViewWildcard`).

## 6. Calculations (Week 10)

66 match, 0 known differences, 0 mismatches. Screenshot: `powerbi/shots/dashboard6.png`.

(In the full run of 23 Dec 2026 two of Studio's own queries, `cum` and `ranks_dense` in the base state, hit Studio's
30-second limit while Desktop was loading, and were counted as mismatches: Studio did not finish the tile. Rerun alone
with `--only 6` the same day: 66 match, 0 mismatches, as above.)

## 7. Intermediate charts (Week 11)

40 match, 0 known differences, 0 mismatches. Screenshot: `powerbi/shots/dashboard7.png`.

## 8. Advanced charts (Week 12)

18 match, 3 known differences, 0 mismatches. Screenshot: `powerbi/shots/dashboard8.png`.

| State | Tile | Result | Detail |
|---|---|---|---|
| base | treemap | known difference | Power BI draws no 'Other'; its 10 groups add up to Studio's |
| window | treemap | known difference | Power BI draws no 'Other'; its 10 groups add up to Studio's |
| regions | treemap | known difference | Power BI draws no 'Other'; its 10 groups add up to Studio's |

## 9. Weeks 10-12 on the hard data

52 match, 4 known differences, 0 mismatches. Screenshot: `powerbi/shots/dashboard9.png`.

| State | Tile | Result | Detail |
|---|---|---|---|
| base | cum | known difference | Unknown: no value in Studio, group omitted in Power BI |
| window | waterfall | known difference | ('step', 'Unknown'): not in Studio, 0 in Power BI; ('step', 'cancelled'): not in Studio, 0 in Power BI; ('step', 'completed'): not in Studio, 0 in Power BI |
| EUR, unknown status | cum | known difference | Unknown: no value in Studio, group omitted in Power BI |
| selection | waterfall | known difference | ('step', 'Unknown'): not in Studio, 0 in Power BI; ('step', 'cancelled'): not in Studio, 0 in Power BI; ('step', 'completed'): not in Studio, 0 in Power BI |

# Week 13: pages, drill-through and tooltip pages

Added by the review of Week 13 (`docs/studio-review-week13.md`). A state on a detail page is Studio's drill: the value, plus everything that restricted the clicked tile (the dashboard's filters, the clicked tile's page filters and the selections on its page); a tooltip state is what `POST /tooltip` runs. Power BI's numbers are the exported measures under the same filters. Each other page was also opened as the active page and photographed (`powerbi/shots/dashboard{n}_{page}.png`).

## 10. Pages, drill-through and tooltips (Week 13)

30 match, 0 known differences, 0 mismatches. Screenshot: `powerbi/shots/dashboard10.png`.

## 11. Pages on the hard data (Week 13)

18 match, 1 known differences, 0 mismatches. Screenshot: `powerbi/shots/dashboard11.png`.

| State | Tile | Result | Detail |
|---|---|---|---|
| details of two statuses, a window and a currency | d_waterfall | known difference | ('step', 'EUR'): not in Studio, 0 in Power BI |

# Weeks 14-15: linked tables

Added by the review of Weeks 14-15 (`docs/studio-review-week14-15.md`). The linked benchmark (`benchmarks/studio_linked`): sales with customers_unique and products, accepted through `POST /relationships`, exported with both lookup files. A lookup field in Power BI is the calculated column on 'data' (`COALESCE(RELATED(...), "Unknown")`) that the visuals and slicers bind to, so a filter on it is the slicer's filter. Dashboard 14 adds keys Power BI could read differently. The relationships are read from the loaded model (`$SYSTEM.TMSCHEMA_RELATIONSHIPS`).

## 12. Linked tables (Weeks 14-15)

61 match, 2 known differences, 0 mismatches. Screenshot: `powerbi/shots/dashboard12.png`.

Relationships in the loaded model:

- sale_date (day) (many) to Date (one), single direction, active
- customer_id (many) to customer_id (one), single direction, active
- product_id (many) to product_id (one), single direction, active

| State | Tile | Result | Detail |
|---|---|---|---|
| base | stack | known difference | ('Unknown', 'Unknown'): 0 in Studio, no row in Power BI |
| category Books and Unknown | stack | known difference | ('Unknown', 'Unknown'): 0 in Studio, no row in Power BI |

## 13. Linked tables on pages, with calculations (Weeks 14-15)

15 match, 0 known differences, 0 mismatches. Screenshot: `powerbi/shots/dashboard13.png`.

Relationships in the loaded model:

- sale_date (day) (many) to Date (one), single direction, active
- customer_id (many) to customer_id (one), single direction, active
- product_id (many) to product_id (one), single direction, active

## 14. Linked tables with odd keys (review)

15 match, 1 known differences, 0 mismatches. Screenshot: `powerbi/shots/dashboard14.png`.

Relationships in the loaded model:

- customer_id (many) to customer_id (one), single direction, active
- product_id (many) to product_id (one), single direction, active

| State | Tile | Result | Detail |
|---|---|---|---|
| segment of the key-less lookup row | k_revenue | known difference | no rows: Studio shows 0, Power BI shows blank |

# 18 Dec 2026: comparisons by date group and a histogram

Added with `docs/studio-powerbi-comparisons.md`. Power BI Desktop 2.161.851.0, `python -m tests.studio.powerbi.compare
--only 15` and `--only 16` (the full run of 23 Dec 2026 gave the same counts for both; at the time the full run was not repeated; `--only 6` and `--only 9`, the dashboards with cards of
`yoy`, `ytd` and the other comparisons, were rerun and are unchanged: 66 match, 0 differences; 52 match, 4 known
differences, 0 mismatches, the same four as before).

Year on year, month on month, previous period and year to date shown by date group are exported (one measure that
also serves a card), and a histogram is a column chart of a count by two calculated columns. A histogram's expected
counts are Studio's own bin query (`histogram.bins_sql`) run on the export's bins under the state's filters; with no
filter Studio's own bins must be the export's bins (labels and counts), or the tile is a mismatch. Under a filter Studio
cuts new bins, so only the counts per export bin are compared. Cards are left out of dashboard 15 (dashboard 6 has them):
a card's earlier period that starts before the Date table's first year is a limit of the card's own measure (see the
document).

The first run of dashboard 15 had 40 mismatches, every one in a state with a date range: `ALLSELECTED` written inside
`CALCULATE` ignored the slicer after the time function replaced its date filter. Held in a variable first
(`VAR _selected = ALLSELECTED('Date'[Date])`), it gives Studio's numbers in every state (probed in Desktop with eight
variants of the year-to-date measure under a 2 March to 29 June window).

## 15. Comparisons by date group and a histogram (18 Dec 2026)

28 match, 44 known differences, 0 mismatches. Screenshot: `powerbi/shots/dashboard15.png`.

Tiles: year on year by month, month on month, previous quarter, previous month, year to date by month, year on year by
year, a table of total, yoy of rows and ytd by quarter, two histograms (amount, quantity). States: no filter; a window
across two years; a window cutting months at both ends; a window ending mid-month in the latest year; a window cutting
March 2025 and March 2026; one region; two regions and a window; a window inside one year.

The 44 known differences are of three kinds (the table of each is in the run's output): a group that Studio shows
as "n/a" (the first groups, whose earlier period does not exist or lies outside the date window) is a blank in
Power BI, which leaves the row out; a histogram's bin with no rows (e.g. `300 to 350: 0 in Studio, no row in Power
BI`); and a histogram under a filter, where Studio re-bins the filtered rows and Power BI keeps the whole data's bins
(the counts per export bin match).

## 16. Comparisons and histograms on the hard data (18 Dec 2026)

9 match, 9 known differences, 0 mismatches. Screenshot: `powerbi/shots/dashboard16.png`.

Undated rows (the Unknown month: "n/a" in Studio, left out by Power BI), missing and negative amounts (rows with no
amount are in no bin and no "(Blank)" bar). States: no filter; status Unknown; completed or Unknown in a window. The
known differences are the same three kinds as above.

Also read from the loaded model: both bin label columns have `SortByColumnID` set to their `(bin start)` column
(`$SYSTEM.TMSCHEMA_COLUMNS`), and screenshot 16 shows the bars in the order of their lower edges (negative bins first).

# Review of the comparisons by date group (23 Dec 2026)

Summary of the full run of 23 Dec 2026 (all 18 dashboards, after the review's three fixes): **0 mismatches between
Studio's numbers and Power BI's** (dashboard 6 rerun alone, see there). Dashboard 17 before the card fix had 6
mismatches (a card's earlier period starting before 1 January 2024: Studio n/a, Power BI a number), and before the
`COALESCE` fix 2 (May 2024 of North, rows with no amounts: month on month Studio -100%, Power BI blank).

Added by `docs/studio-review-powerbi-comparisons.md`. Dashboard 17 runs on the clean data moved 366 days earlier (`leap_file`: 1 Jan 2024 onwards, so the first year is a leap year with rows on 29 February): cards whose earlier period starts before the Date table's first day, every comparison at every grain, year to date across a year boundary. Dashboard 18 puts comparisons on the linked data, with a lookup filter, a click on a lookup bar and a detail page.

## 17. First year, leap day and every grain (23 Dec 2026)

106 match, 50 known differences, 0 mismatches. Screenshot: `powerbi/shots/dashboard17.png`.

| State | Tile | Result | Detail |
|---|---|---|---|
| base | yoy_month | known difference | 2024-01: no value in Studio, group omitted in Power BI; 2024-02: no value in Studio, group omitted in Power BI; 2024-03: no value in Studio, group omitted in Power BI; 2024-04: no value in Studio, gro |
| base | yoy_quarter | known difference | 2024-Q1: no value in Studio, group omitted in Power BI; 2024-Q2: no value in Studio, group omitted in Power BI; 2024-Q3: no value in Studio, group omitted in Power BI; 2024-Q4: no value in Studio, gro |
| base | mom_quarter | known difference | 2024-Q1: no value in Studio, group omitted in Power BI; 2024-Q2: no value in Studio, group omitted in Power BI; 2024-Q3: no value in Studio, group omitted in Power BI; 2024-Q4: no value in Studio, gro |
| base | before_year | known difference | 2024: no value in Studio, group omitted in Power BI |
| 15 Feb 2024 to 31 Dec 2024 (the reported card) | yoy_month | known difference | 2024-02: no value in Studio, group omitted in Power BI; 2024-03: no value in Studio, group omitted in Power BI; 2024-04: no value in Studio, group omitted in Power BI; 2024-05: no value in Studio, gro |
| 15 Feb 2024 to 31 Dec 2024 (the reported card) | yoy_quarter | known difference | 2024-Q1: no value in Studio, group omitted in Power BI; 2024-Q2: no value in Studio, group omitted in Power BI; 2024-Q3: no value in Studio, group omitted in Power BI; 2024-Q4: no value in Studio, gro |
| 15 Feb 2024 to 31 Dec 2024 (the reported card) | mom_quarter | known difference | 2024-Q1: no value in Studio, group omitted in Power BI; 2024-Q2: no value in Studio, group omitted in Power BI; 2024-Q3: no value in Studio, group omitted in Power BI; 2024-Q4: no value in Studio, gro |
| 15 Feb 2024 to 31 Dec 2024 (the reported card) | before_year | known difference | 2024: no value in Studio, group omitted in Power BI |
| 15 Feb 2024 to 20 Mar 2024 | yoy_month | known difference | 2024-02: no value in Studio, group omitted in Power BI; 2024-03: no value in Studio, group omitted in Power BI |
| 15 Feb 2024 to 20 Mar 2024 | yoy_quarter | known difference | 2024-Q1: no value in Studio, group omitted in Power BI |
| 15 Feb 2024 to 20 Mar 2024 | mom_quarter | known difference | 2024-Q1: no value in Studio, group omitted in Power BI |
| 15 Feb 2024 to 20 Mar 2024 | before_year | known difference | 2024: no value in Studio, group omitted in Power BI |
| 10 Jan 2024 to 20 Feb 2024 | yoy_month | known difference | 2024-01: no value in Studio, group omitted in Power BI; 2024-02: no value in Studio, group omitted in Power BI |
| 10 Jan 2024 to 20 Feb 2024 | yoy_quarter | known difference | 2024-Q1: no value in Studio, group omitted in Power BI |
| 10 Jan 2024 to 20 Feb 2024 | mom_quarter | known difference | 2024-Q1: no value in Studio, group omitted in Power BI |
| 10 Jan 2024 to 20 Feb 2024 | before_year | known difference | 2024: no value in Studio, group omitted in Power BI |
| 1 Jan 2024 to 31 Jan 2024 | yoy_month | known difference | 2024-01: no value in Studio, group omitted in Power BI |
| 1 Jan 2024 to 31 Jan 2024 | yoy_quarter | known difference | 2024-Q1: no value in Studio, group omitted in Power BI |
| 1 Jan 2024 to 31 Jan 2024 | mom_quarter | known difference | 2024-Q1: no value in Studio, group omitted in Power BI |
| 1 Jan 2024 to 31 Jan 2024 | before_year | known difference | 2024: no value in Studio, group omitted in Power BI |
| 29 Feb 2024 to 31 Mar 2024 | yoy_month | known difference | 2024-02: no value in Studio, group omitted in Power BI; 2024-03: no value in Studio, group omitted in Power BI |
| 29 Feb 2024 to 31 Mar 2024 | yoy_quarter | known difference | 2024-Q1: no value in Studio, group omitted in Power BI |
| 29 Feb 2024 to 31 Mar 2024 | mom_quarter | known difference | 2024-Q1: no value in Studio, group omitted in Power BI |
| 29 Feb 2024 to 31 Mar 2024 | before_year | known difference | 2024: no value in Studio, group omitted in Power BI |
| February 2025 | yoy_month | known difference | 2025-02: no value in Studio, group omitted in Power BI |
| February 2025 | yoy_quarter | known difference | 2025-Q1: no value in Studio, group omitted in Power BI |
| February 2025 | mom_quarter | known difference | 2025-Q1: no value in Studio, group omitted in Power BI |
| February 2025 | before_year | known difference | 2025: no value in Studio, group omitted in Power BI |
| 1 Mar 2024 to 31 Mar 2024 | yoy_month | known difference | 2024-03: no value in Studio, group omitted in Power BI |
| 1 Mar 2024 to 31 Mar 2024 | yoy_quarter | known difference | 2024-Q1: no value in Studio, group omitted in Power BI |
| 1 Mar 2024 to 31 Mar 2024 | mom_quarter | known difference | 2024-Q1: no value in Studio, group omitted in Power BI |
| 1 Mar 2024 to 31 Mar 2024 | before_year | known difference | 2024: no value in Studio, group omitted in Power BI |
| 15 Nov 2024 to 20 Feb 2025 | yoy_month | known difference | 2024-11: no value in Studio, group omitted in Power BI; 2024-12: no value in Studio, group omitted in Power BI; 2025-01: no value in Studio, group omitted in Power BI; 2025-02: no value in Studio, gro |
| 15 Nov 2024 to 20 Feb 2025 | yoy_quarter | known difference | 2024-Q4: no value in Studio, group omitted in Power BI; 2025-Q1: no value in Studio, group omitted in Power BI |
| 15 Nov 2024 to 20 Feb 2025 | mom_quarter | known difference | 2024-Q4: no value in Studio, group omitted in Power BI; 2025-Q1: no value in Studio, group omitted in Power BI |
| 15 Nov 2024 to 20 Feb 2025 | before_year | known difference | 2024: no value in Studio, group omitted in Power BI; 2025: no value in Studio, group omitted in Power BI |
| 2025 Q1 and one region | yoy_month | known difference | 2025-01: no value in Studio, group omitted in Power BI; 2025-02: no value in Studio, group omitted in Power BI; 2025-03: no value in Studio, group omitted in Power BI |
| 2025 Q1 and one region | yoy_quarter | known difference | 2025-Q1: no value in Studio, group omitted in Power BI |
| 2025 Q1 and one region | mom_quarter | known difference | 2025-Q1: no value in Studio, group omitted in Power BI |
| 2025 Q1 and one region | before_year | known difference | 2025: no value in Studio, group omitted in Power BI |
| North, whose May 2024 has no amounts | yoy_month | known difference | 2024-01: no value in Studio, group omitted in Power BI; 2024-02: no value in Studio, group omitted in Power BI; 2024-03: no value in Studio, group omitted in Power BI; 2024-04: no value in Studio, gro |
| North, whose May 2024 has no amounts | yoy_quarter | known difference | 2024-Q1: no value in Studio, group omitted in Power BI; 2024-Q2: no value in Studio, group omitted in Power BI; 2024-Q3: no value in Studio, group omitted in Power BI |
| North, whose May 2024 has no amounts | mom_quarter | known difference | 2024-Q1: no value in Studio, group omitted in Power BI; 2024-Q2: no value in Studio, group omitted in Power BI; 2024-Q3: no value in Studio, group omitted in Power BI |
| North, whose May 2024 has no amounts | before_year | known difference | 2024: no value in Studio, group omitted in Power BI |
| North, whose May 2024 has no amounts | by_month | known difference | 2024-05: 0 in Studio, blank in Power BI; 2024-06: 0 in Studio, blank in Power BI |
| a region clicked, 15 Feb 2024 to 30 Apr 2025 | yoy_month | known difference | 2024-02: no value in Studio, group omitted in Power BI; 2024-03: no value in Studio, group omitted in Power BI; 2024-04: no value in Studio, group omitted in Power BI; 2024-05: no value in Studio, gro |
| a region clicked, 15 Feb 2024 to 30 Apr 2025 | yoy_quarter | known difference | 2024-Q1: no value in Studio, group omitted in Power BI; 2024-Q2: no value in Studio, group omitted in Power BI; 2024-Q3: no value in Studio, group omitted in Power BI; 2024-Q4: no value in Studio, gro |
| a region clicked, 15 Feb 2024 to 30 Apr 2025 | mom_quarter | known difference | 2024-Q1: no value in Studio, group omitted in Power BI; 2024-Q2: no value in Studio, group omitted in Power BI; 2024-Q3: no value in Studio, group omitted in Power BI; 2024-Q4: no value in Studio, gro |
| a region clicked, 15 Feb 2024 to 30 Apr 2025 | before_year | known difference | 2024: no value in Studio, group omitted in Power BI; 2025: no value in Studio, group omitted in Power BI |
| a region clicked, 15 Feb 2024 to 30 Apr 2025 | by_month | known difference | 2024-05: 0 in Studio, blank in Power BI; 2024-06: 0 in Studio, blank in Power BI |

## 18. Linked tables and a detail page with comparisons (23 Dec 2026)

16 match, 6 known differences, 0 mismatches. Screenshot: `powerbi/shots/dashboard18.png`.

Relationships in the loaded model:

- sale_date (day) (many) to Date (one), single direction, active
- customer_id (many) to customer_id (one), single direction, active
- product_id (many) to product_id (one), single direction, active

| State | Tile | Result | Detail |
|---|---|---|---|
| base | quarters | known difference | 2025-Q1: no value in Studio, group omitted in Power BI |
| segment Consumer | quarters | known difference | 2025-Q1: no value in Studio, group omitted in Power BI |
| a window and category Books | quarters | known difference | 2025-Q1: no value in Studio, group omitted in Power BI; 2025-Q2: no value in Studio, group omitted in Power BI |
| click Corporate, window | quarters | known difference | 2025-Q1: no value in Studio, group omitted in Power BI; 2025-Q2: no value in Studio, group omitted in Power BI |
| details of Consumer | d_months | known difference | 2025-01: no value in Studio, group omitted in Power BI |
| details of Unknown in a window | d_months | known difference | 2025-02: no value in Studio, group omitted in Power BI |

## Checklist (what was checked, and how)

| Item | How | Result |
|---|---|---|
| The TMDL files read in Power BI's own parser | `TmdlSerializer.DeserializeDatabaseFromFolder` from Desktop's `Microsoft.PowerBI.Tabular.dll` | Pass: tables, relationship and measures read, no errors |
| The project opens in Desktop and loads the data | Opened the `.pbip`, set `DataFolder`, full refresh through TOM | Pass for all nine dashboards |
| Every measure gives Studio's number, under every state | DAX `EVALUATE` per tile and state through ADOMD, against Studio's query on DuckDB | Pass: 0 mismatches over 395 tile-state comparisons (212 on dashboards 1-5, 183 on 6-9) |
| Totals display as Studio shows them | DAX `FORMAT` with the exported format string against Studio's display text | Pass (whole-number columns use `#,0`) |
| Sorting and top-N as drawn | Screenshots 4 and 5 (value order, label order A to Z and Z to A, top 5, bottom 8, lowest ten) | Pass: bars appear in the order Studio ranks them |
| Both currencies | Dashboard 3 (two currencies, with and without a currency filter) | Pass |
| Refunds and negative amounts | Dashboard 4 | Pass: negative bars and the least value shown |
| Missing values | Dashboard 2 | Known differences only (see below) |
| Calculations (yoy, mom, previous period, ytd, shares, running totals, ranks) | Dashboards 6 and 9, by month, by region and as cards, under date windows, a mid-month window and selections | Pass after the review's fixes (see `docs/studio-review-week10-12.md`) |
| Week 11 charts as drawn | Screenshots 7 and 9: stacked and 100% stacked bars, area, stacked area, combo, pie, donut, matrix, scatter | Pass (the stacked bar is `columnChart`) |
| Conditional formatting as drawn | Screenshot 7: a colour scale, an amber between-threshold and data bars on a table, two thresholds on a matrix | Pass once each colour's selector names every cell (`dataViewWildcard`) |
| Week 12 charts and their roles | Screenshots 8 and 9: waterfall, funnel, treemap, two gauges, two small multiples; roles read from Desktop's own visual capabilities | Pass: every role name Studio writes is Desktop's; the small-multiples well is `Rows` |
| Linked tables (Weeks 14-15): the relationships | `$SYSTEM.TMSCHEMA_RELATIONSHIPS` read from the loaded model of dashboards 12-14 | Pass: each link is many (data) to one (lookup), single direction, active, beside the Date relationship |
| Linked tables: Unknown and lookup filters | Dashboards 12-14: lookup dimensions, filters on lookup fields with and without Unknown, a click on Unknown, a page filter, a detail and a tooltip page on a lookup field, a table named `order` | Pass: Unknown is a group in Power BI as in Studio (screenshot 12); a filter on the calculated column (what the slicer binds to) gives Studio's totals |
| Linked tables: keys Power BI reads differently | Dashboard 14 and the review's own runs | A lookup row with no key stopped the model loading (now left out of the export); a key or value with a space at the end is one value with the same text without it (now blocked); an empty-text key matches as in Studio |

## Known limits

- The numbers were compared through DAX that mirrors each state of the dashboard. Nobody clicked the slicers and
  bars in Desktop; the drawn report was checked from screenshots only.
- Power BI compares text without regard to capitals or to spaces at the end, Studio does not. An export is
  **blocked** when a text field in use has values that differ only by capitals or trailing spaces (the reason names
  the field and the values); for a linked table also its keys, and main keys that would match only so.
- A total over no rows is blank in Power BI and 0 in Studio. A missing category is blank in Power BI and "Unknown"
  in Studio. Both are listed as known differences above, not hidden.
- Cards abbreviate large numbers (1.31M); the exact value is in the measure.
- Not carried over: the grain switch, the filters chosen in the browser, the table tile's 500-row cut.
- Week 9 was checked on Power BI Desktop 2.161.732.0; Desktop then updated itself, and all nine dashboards were
  checked on 2.161.851.0.
- A waterfall whose two periods lie outside the date filter draws nothing in Studio and zero steps in Power BI;
  a treemap has no "Other" in Power BI.
- The funnel's role names (Category, Y) were not found in Desktop's installed files; the funnel draws with them.
