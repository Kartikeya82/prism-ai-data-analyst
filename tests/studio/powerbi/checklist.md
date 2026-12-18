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
