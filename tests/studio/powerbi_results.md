# Power BI results (Weeks 9-13)

Power BI Desktop 2.161.851.0; checked 18 Dec 2026 by `python -m tests.studio.powerbi.compare`. Each tile's numbers are the exported model's own measures, run in Power BI Desktop under the same filters and selections as Studio (see the script for how a state becomes a query), compared with Studio's tile: values to 1e-9, group by group, the ranking of groups, and each total's display text against DAX `FORMAT` with the exported format string.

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

## Known limits

- The numbers were compared through DAX that mirrors each state of the dashboard. Nobody clicked the slicers and
  bars in Desktop; the drawn report was checked from screenshots only.
- Power BI compares text without regard to capitals, Studio does not. An export is **blocked** when a text field in
  use has values that differ only by capitals (the reason names the field and the values).
- A total over no rows is blank in Power BI and 0 in Studio. A missing category is blank in Power BI and "Unknown"
  in Studio. Both are listed as known differences above, not hidden.
- Cards abbreviate large numbers (1.31M); the exact value is in the measure.
- Not carried over: the grain switch, the filters chosen in the browser, the table tile's 500-row cut.
- Week 9 was checked on Power BI Desktop 2.161.732.0; Desktop then updated itself, and all nine dashboards were
  checked on 2.161.851.0.
- A waterfall whose two periods lie outside the date filter draws nothing in Studio and zero steps in Power BI;
  a treemap has no "Other" in Power BI.
- The funnel's role names (Category, Y) were not found in Desktop's installed files; the funnel draws with them.
