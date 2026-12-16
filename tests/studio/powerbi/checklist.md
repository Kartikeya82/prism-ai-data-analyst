## Checklist (what was checked, and how)

| Item | How | Result |
|---|---|---|
| The TMDL files read in Power BI's own parser | `TmdlSerializer.DeserializeDatabaseFromFolder` from Desktop's `Microsoft.PowerBI.Tabular.dll` | Pass: tables, relationship and measures read, no errors |
| The project opens in Desktop and loads the data | Opened the `.pbip`, set `DataFolder`, full refresh through TOM | Pass for all five dashboards |
| Every measure gives Studio's number, under every state | DAX `EVALUATE` per tile and state through ADOMD, against Studio's query on DuckDB | Pass: 0 mismatches over 212 tile-state comparisons |
| Totals display as Studio shows them | DAX `FORMAT` with the exported format string against Studio's display text | Pass (whole-number columns use `#,0`) |
| Sorting and top-N as drawn | Screenshots 4 and 5 (value order, label order A to Z and Z to A, top 5, bottom 8, lowest ten) | Pass: bars appear in the order Studio ranks them |
| Both currencies | Dashboard 3 (two currencies, with and without a currency filter) | Pass |
| Refunds and negative amounts | Dashboard 4 | Pass: negative bars and the least value shown |
| Missing values | Dashboard 2 | Known differences only (see below) |

## Known limits

- The numbers were compared through DAX that mirrors each state of the dashboard. Nobody clicked the slicers and
  bars in Desktop; the drawn report was checked from screenshots only.
- Power BI compares text without regard to capitals, Studio does not. An export is **blocked** when a text field in
  use has values that differ only by capitals (the reason names the field and the values).
- A total over no rows is blank in Power BI and 0 in Studio. A missing category is blank in Power BI and "Unknown"
  in Studio. Both are listed as known differences above, not hidden.
- Cards abbreviate large numbers (1.31M); the exact value is in the measure.
- Not carried over: the grain switch, the filters chosen in the browser, the table tile's 500-row cut.
- Checked on Power BI Desktop 2.161.732.0 only.
