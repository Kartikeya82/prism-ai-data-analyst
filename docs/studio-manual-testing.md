# Prism Studio: testing by hand

Written 17 Dec 2026 for one person clicking through the app. Each step says what to do and what you
should see. If what you see is different, note the step number and what happened.

## Before you start

1. Start the backend from the repository folder: `uvicorn backend.main:app --reload` (port 8000).
2. Start the frontend: `cd frontend`, then `npm run dev`. Open http://localhost:5173.
3. Use the test file `benchmarks/studio_clean.parquet` (20,000 made-up orders). The requests in
   section 6 are written for its columns: `order_date`, `shipment_date`, `delivery_date`, `region`,
   `product`, `currency`, `amount`, `quantity`, `status`. Any CSV works for the other sections; use its
   own column names.
4. `benchmarks/studio_hard.parquet` is the same kind of file with problems on purpose (misspelt and
   missing regions, refunds, two currencies). It is used in a few steps below.

## 1. Opening Studio

1. Go to http://localhost:5173/app and load `studio_clean.parquet` with the upload button.
2. Press **Advanced analytics** at the top right. (It is greyed out until a file is open.)
   - Studio opens in a new tab at `/studio?dataset=<id>`.
3. Studio can also be opened by typing `http://localhost:5173/studio`: you see "Pick a dataset" and a
   list. Choosing one opens it.
4. You should see a starter dashboard built by rule (no model): three number tiles ("Total amount",
   "Rows", "Average amount"), a line "Total amount by month", a bar "Total amount by region" and a
   table "Top 10 product". Above them: Undo, Redo, an Engine menu, "Export…", two filters
   (`order_date` and `region`), a Year / Quarter / Month switch and a box "Say what to change".
5. Under the heading a grey line reads "Data version … · engine … · Compatible · N queries".

**Important about reloading.** Opening `/studio?dataset=<id>` makes a new starter dashboard every
time, so a plain reload starts again. To come back to the same dashboard (needed in sections 7 and 9),
add its id to the address: `/studio?dataset=<dataset id>&dashboard=<dashboard id>`. The page does not
show the dashboard id; this command, run from the repository folder, prints the newest ones:

```
.venv/Scripts/python -c "import sqlite3;c=sqlite3.connect('file:.prism/prism.db?mode=ro',uri=True);print(*c.execute('select id, dataset_id, created_at from studio_dashboards order by created_at desc limit 3'),sep='\n')"
```

Each line is: dashboard id, dataset id, when it was made.

## 2. The opening animation

1. Open or reload a Studio page and watch the first two seconds.
2. You should see a double helix of dots slide in from both sides across the screen, then gather into
   the Prism pyramid from the home screen, which spins. When the dashboard is ready the pyramid flies
   to the Prism mark at the top left of the header while the screen fades, and the dashboard shows
   through.
3. It plays on every page load. If your computer is set to reduce motion (Windows: Settings >
   Accessibility > Visual effects > Animation effects off), there is no animation.
4. Check that nothing is left on screen afterwards and the page can be clicked.

## 3. The filter bar

Date filter (`order_date`):

1. Press the `order_date` button. A calendar drops down, on the latest month the data has (June 2026
   for this file). Days outside the data's dates are faded and cannot be picked.
2. Use ‹ and › to change month. Click a start day, then an end day. The two days are filled, the days
   between are shaded.
3. Nothing changes on the dashboard yet. Press **Apply**: the calendar closes, the button shows the
   range, a chip such as "order_date: 2025-03-01 to 2025-03-31" appears, and every tile reruns (they
   grey out with "Updating…" and then show new numbers).
4. Open it again and press **Clear**: the range and the chip go, the numbers come back.
5. Open it, pick a day, then press **Escape**: it closes and nothing changes. Open it again and click
   anywhere outside it: it closes and nothing changes.
6. Empty result: click the June 2026 point on the line (section 5), then set the `order_date` range to
   January 2025 and Apply. No order is in both, so the number tiles say "No data for this selection"
   and list the active filters, instead of showing 0. "Clear all" brings the numbers back.

Category filter (`region`):

1. Press `region`. A list of the four regions drops down with tick boxes, "0 of 4 chosen",
   "Select all" and "None".
2. Tick North and South. The dashboard does not change yet. Press **Apply**: the button reads
   "North, South", a chip appears, the tiles rerun.
3. **Clear** empties it. **Escape** and clicking outside close it without changing anything.
4. A search box appears only when a filter has more than 8 values. To see it, type
   `add a filter on product` in the ask box (section 6), press Ask, then Apply. Open the new `product`
   filter (40 values), type `P001` in Search: the list narrows. Text that matches nothing shows
   "Nothing matches …". With 3 or more values ticked the button reads "3 chosen" (and so on).
5. Chips: each chip has an ×, which removes that filter. "Clear all" removes all filters and selections
   but keeps the Year / Quarter / Month choice.
6. Reload the page with the address as it is: the filters come back, because they are kept in the
   address (the `#s=` part). (The dashboard itself is a new starter one, unless the address has
   `&dashboard=`; see section 1.)

## 4. Year, Quarter, Month and tile titles

1. Press **Quarter**. The line now has points such as `2025-Q1`, and its title changes from "Total
   amount by month" to "Total amount by quarter".
2. Press **Year**: points `2025`, `2026`, title "… by year". Press **Month** to go back.
3. Titles that do not end in "by month", "by quarter" or "by year" do not change. A title you renamed
   (section 6) keeps your name.
4. Rows with no date are grouped as "Unknown" (try this on `studio_hard.parquet`).

## 5. Cross-filtering by clicking

1. Click the North bar on "Total amount by region". The bar tile highlights North; every other tile
   reruns for North only. A chip "Total amount by region: North" appears.
2. Click North again: the selection is removed.
3. Click North, then hold **Ctrl** (Cmd on a Mac) and click South: both are selected and the other tiles
   show North or South together.
4. Click a point on the line: the other tiles show that month (or quarter, or year) only.
5. A bar selection and a line selection together combine: both must hold.
6. "Clear all" removes them.

## 6. Asking for changes in plain English

Type in the box "Say what to change" and press **Ask**. Asking never changes anything by itself: you
get either a summary with **Apply** and **Cancel**, a question with buttons to choose from, or a
sentence saying why not. After each change, press **Undo** (section 7) to put the dashboard back, so
that the next request starts from the starter dashboard. Filter values set by a request (14, 17, 18
below) are not part of Undo: remove them with their chip first, then press Undo (see the known problem
in section 7).

Requests that should work on `studio_clean.parquet` (no model needed unless marked):

1. `change "Total amount by month" to a bar chart`: Apply, and the line becomes bars.
2. `make the line chart a table`: Apply. The line tile becomes a table of totals by month. **The page
   must not go blank**; the other tiles stay. (This was a bug fixed on 17 Dec 2026.)
3. `turn the table into a bar chart`: the "Top 10 product" table becomes a bar.
4. `rename "Rows" to "Order count"`: the tile's title changes.
5. `rename the line chart as "Monthly trend"`: the title changes; it no longer follows the grain switch.
6. `add a filter on product`: a new `product` filter appears in the bar.
7. `add a filter for shipment_date`: a new date filter appears.
8. `add a filter on date`: a question "Which column do you mean by 'date'?" with `order_date`,
   `shipment_date`, `delivery_date`. Pressing `shipment_date` gives the change to apply; pressing
   `order_date` says there is already a filter on it.
9. `remove the filter on order_date`: the date filter goes.
10. `remove the rows tile`: the "Rows" tile goes.
11. `change the grain to quarter`, then `group dates by year`: the line's dates change.
12. `show top 5 products`: the table shows 5 rows.
13. `show top products`: a question "How many?" with Top 5, Top 10, Top 20.
14. `only North`: sets the region filter to North (a chip appears) once you press Apply.
15. `only north` (lower case): a question saying 'north' is not a value in the data exactly, with
    "region: North" to choose.
16. `show only this year`: a question "Which date do you mean?", with `order_date (the main date)`
    marked.
17. `only last year using shipment_date`: adds a `shipment_date` filter set to last year.
18. `exclude cancelled`: adds a `status` filter keeping "completed".
19. Uses the model (needs the model key in `.env`): `add a KPI for the average order quantity`, and
    `show quantity by status as a bar chart`. The summary says "(proposed by the model)". Read it
    before pressing Apply; the model's answer can differ from run to run.
20. On `studio_hard.parquet`: `exclude cancelled` asks how a cancelled order is marked
    (`status = "cancelled"` or a negative amount).

Requests that are refused on purpose (nothing on the dashboard may change):

1. `add a pie chart of amount by region`: refused. Studio has only number, bar, line and table tiles.
   This one goes to the model, so the wording varies (for example "That change would not work: …" or
   a sentence from the model); either way there is no Apply button that adds a pie.
2. `turn the bar chart into a line chart`: "That change would not work: … is not grouped by year,
   quarter or month."
3. `make the number tile a bar chart`: asks "Which tile?"; choosing one answers "A number tile has no
   chart type to change."
4. `change the grain to month`: "Dates are already grouped by month."
5. `add a filter on order_date`: "There is already a filter on 'order_date'."
6. `add a filter on colour`: "The data has no column that matches 'colour'."
7. `exclude negative amount`: says a filter cannot leave out rows by their sign.
8. `add a tile for profit` (model): refused, the data has no profit column.

## 7. Undo and redo

1. Make two changes (for example requests 4 and 10 above).
2. Press **Undo** twice: the dashboard goes back one change at a time. **Redo** brings them back.
3. After an Undo, make a new change: Redo is now greyed out (what could have been redone is dropped).
4. Moving or resizing a tile (section 8) is a change too, and can be undone.
5. Undo is greyed out on a new starter dashboard, which has nothing to undo.

**Known problem (found 17 Dec 2026 while writing this guide, not fixed).** The view keeps filter values
and clicked selections that the dashboard no longer has a place for, and the next run is then refused:

- After `exclude cancelled` (Apply), pressing Undo removes the `status` filter but not its value. The
  page shows "There is no filter called 'status'." and the numbers stop updating. The same happens
  after asking to remove a filter that has a value set. There is no chip to remove it; to recover, use
  "Clear all" if it is shown, or delete the `#s=…` part of the address and reload.
- With a point on the line selected, `make the line chart a table` (Apply) shows "'trend' is not a bar
  or a line, so nothing on it can be selected." The page does not go blank; remove the selection's chip
  to recover.

## 8. Moving and resizing tiles

1. Hover over a tile. A small ⠿ handle shows at its top right, and a corner handle at its bottom right.
2. Drag the ⠿ handle: a dashed outline shows where the tile would go, snapped to a 12-column grid. Where
   it would overlap another tile the outline is faint and the tile does not move there.
3. Drag the corner handle to make a tile wider or taller.
4. Let go: the layout is saved straight away.
5. Reload using the address with `&dashboard=<id>` (section 1): the tiles are where you left them.
   (Reloading the plain `?dataset=` address makes a new starter dashboard, so it will not show your
   layout.)

## 9. "How this is calculated"

1. Under each finished tile there is a level ("Verified", "Query checked", "Spec checked" or "Check
   failed") and a link **How this is calculated**.
2. Press it: a panel opens over the tiles below (the tile itself does not grow). It shows the method in
   words, what the level means, each check that ran and whether it passed, the query, and "Run on
   <engine>, data version <id>".
3. On this small file most tiles should say **Verified** (worked out a second way and agreed). Growth
   tiles are never Verified.
4. Press the link again to close the panel.

## 10. Two windows on one dashboard

1. Open the dashboard with its full address, `…/studio?dataset=<id>&dashboard=<id>`.
2. Open a **new browser window** (Ctrl+N) and paste the same address. Do not use "Duplicate tab": it
   copies the window's name, so the two count as one window.
3. The second window shows "This dashboard is open for editing in another window, so this one is
   read-only." with **Take over editing**. Undo, Redo, the ask box and dragging are switched off there.
   Filters and clicking still work (they change only that window's view).
4. Press **Take over editing** in the second window. Within about 10 seconds the first window shows the
   read-only notice instead.
5. Close the window that holds editing. The lock lapses after 30 seconds without a check-in, and the
   other window becomes editable by itself within about 40 seconds.

## 11. The Engine menu

1. The menu has **Automatic** (Prism's rule; on a small file that is DuckDB), **Spark** and
   **DuckDB**. The choice holds for this view only; it is not saved in the dashboard.
2. Choose **Spark** on `studio_clean.parquet`. Spark needs JDK 17 installed. The first Spark run starts
   Java and can take more than 30 seconds. The grey line then says engine `spark-local`, and the numbers
   should be the same as on DuckDB.
3. If Spark cannot run, or a tile fails on Spark, a notice shows the reason with **Retry** (run the same
   thing again) and **Switch dashboard to DuckDB**. Switching reruns on DuckDB and shows "Results now
   come from duckdb, not spark-local: the dashboard was switched to a different engine". Nothing
   switches by itself.
4. Choose **DuckDB** to go back.

A failed Spark tile is hard to cause on purpose; the tests simulate it. If you see one, check the two
buttons above.

## 12. Export to HTML

1. Press **Export…**. A panel opens with "Export as one HTML file".
2. **Summary (no rows of the data)** is chosen first. The panel lists what the file will hold (on this
   file: "4 ready-made views, one for each value of the filters that have 20 or fewer values") and, under
   "Not available in the file", "order_date: Date ranges need the live dashboard." Press **Export**: a
   file `…-dashboard.html` downloads.
3. Open the file with your network switched off. It should open, show the same numbers as the screen,
   and offer a view for each region. It holds no rows of your data, and has no grain switch.
4. Choose **Include the data (the rows as filtered now)**. The panel shows the number of rows, the size
   and a warning before anything is written. The limit is 50 MB; over it, Export is greyed out and the
   panel says to narrow the filters or choose the summary file. Export, open it: the rows are in a table.
5. **Close** closes the panel.

## 13. Export to Power BI

1. In the Export panel, the "Power BI project" part shows the size of the rows (limit 200 MB) and
   **Download Power BI project**. Press it: a zip downloads.
2. Unzip it anywhere and keep the folders together.
3. Open Power BI Desktop (written against version 2.161.732.0). Developer mode for Power BI projects
   must be on: Options > Preview features. File > Open > the `.pbip` file.
4. Power BI asks for the parameter **DataFolder**: give the full path of the zip's `data` folder,
   ending in a backslash, for example `C:\Users\you\Downloads\<name>\data\`.
5. Press **Refresh**. You should see one page: a card per total, the bar, line and table, and a slicer
   per filter. Clicking a bar or a line point filters the other visuals.
6. Compare with Studio. The numbers should match, with these known differences:
   - a total over no rows is blank in Power BI, 0 in Studio;
   - a missing category is blank in Power BI, "Unknown" in Studio;
   - cards shorten large numbers (1.31M);
   - the grain switch and the filters you chose in the browser are not carried over;
   - Studio's levels (Verified, Query checked) do not travel.
7. Blocked on purpose: open `studio_hard.parquet` in Studio, ask `add a filter on region` and Apply,
   then open Export. The Power BI part should name `region` and say its values differ only by capital
   letters ('North' / 'north'), which Power BI would merge, and offer no download.
8. The full automated comparison (212 tile-and-filter comparisons, 0 mismatches, 6 known differences)
   is in `tests/studio/powerbi_results.md`.

## 13b. Weeks 10 to 15: calculations, charts, pages, linked tables

These were built on 17-18 Dec 2026 and have not been clicked through in a browser. Restart the backend first
(`uvicorn backend.main:app --reload`) so the new routes are loaded.

1. **Calculations.** Open `studio_clean.parquet`. Type `show year over year revenue`, then `add a running total of
   revenue by month`, `rank products by revenue`, `percent of total revenue by region`. Each should add a tile whose
   title says what it is. Hover "How this is calculated" on one: it should name the base figure.
2. **Charts.** Ask for `a pie of revenue by region`, `stacked bar of revenue by region and channel`, `a histogram of
   revenue`, `a heatmap of revenue by region and month`, `a waterfall of revenue year over year`, `a funnel`, `a
   treemap`, `a gauge of revenue target 100000`. Each should draw; ask for a calculation on a pie and it should say
   charts take base measures only.
3. **Pages.** Ask `add a page called Details`. A page tab bar appears. Add a tile to the second page, switch pages,
   and check the filters follow the page's rule.
4. **Drill-through and tooltips.** Add a detail page and a tooltip page, then click a bar: the drill-through should
   open the detail page filtered to that bar. Hover a bar with a tooltip page set.
5. **Linked tables.** Open `benchmarks/studio_linked/` files as three datasets (sales, customers_unique, products).
   In the relationship editor, link `sales.customer_id` to `customers_unique.customer_id`. Then ask `revenue by
   customers_unique segment`: a group "Unknown" should hold the orphan rows (customers C9001 to C9020 and blanks) and
   the groups should add up to the total. Try linking `sales` to `customers` (with C0007 twice): it should be refused
   and name C0007.
6. **Export of linked tables.** Download the Power BI project for that dashboard, set `DataFolder`, refresh: the
   model view should show many-to-one links, and the "Unknown" group should be there.
7. **Spark.** Switch the Engine menu to Spark on the linked dashboard (Parquet files): the numbers should equal
   DuckDB's.

## 14. Still waiting on a manual test (main app, `/app`)

CLAUDE.md lists two manual tests that have not been done yet. Both are in the main app, not in
Studio.

### Phase 3: preparation and modelling (`docs/phase3-decisions.md`)

Load `data/demo_orders.csv` (5,000 orders), then ask:

1. `clean the dataset`: a checklist of steps (duplicates, fills, conversions on; dropping a column over
   50% missing off). Tick, approve: a new version `…_v2` is made and the chat switches to it.
2. `encode the categorical columns`, then `scale the numeric columns`: each proposes steps to tick and
   approve, and makes a new version. Afterwards an answer about a scaled column says it is not in the
   original units.
3. `is there a significant difference in revenue between regions`: the test is picked by rule; the
   answer shows the p-value, the effect size and the number of rows.
4. `what factors affect revenue`: a regression; the method ends "An association in these figures is
   not a cause."
5. `predict whether an order will be returned` (about 20 s): three models compared by
   cross-validation, then scored on rows they never saw. Then `explain the best model` (about 25 s).
6. `find clusters`: k-means, with how well the groups separate.

### Plan v3 priorities 1 to 4 (`docs/v3-amendments.md`)

1. **Trust fixes.** A simple total such as `total revenue by region` is recounted; one grouped by
   date says "Not recounted". `why did revenue drop in March?` and `what if we raise prices?` are
   refused under "Outside what this data can show"; `why did you use that method?` is still answered.
2. **Several files.** Load an Excel workbook with two sheets: each sheet becomes its own table (an
   empty sheet is named with the reason). Use "Combine with another table" to join or stack two
   tables: it shows what would happen and runs only when you approve.
3. **Forecasting.** On `data/demo_orders.csv`: `forecast revenue for the next 3 months` (Holt-Winters
   or ARIMA, tried on held-back periods), `is revenue stationary?`, `is there a trend in revenue?`.
   `forecast revenue by region` is declined with the reason.
4. **PostgreSQL.** `docker compose --profile pg up -d postgres`, connect to
   `postgresql://postgres@127.0.0.1:5433/shop`, press "Ask about a sample" on a table: 500 random rows
   are saved, and every answer says it comes from a sample whose totals are not the table's.

## Known limits (from `docs/studio-decisions.md`, the Power BI README and CLAUDE.md)

- Tile types: number, bar, line, table, plus the 19 chart kinds of Weeks 11 and 12 (box plot, bullet and sankey are
  Studio-only and cannot be exported to Power BI). Calculations (year over year and so on) work on the original four.
- Missing values show as "Unknown"; a real value spelt "Unknown" would merge with them.
- Currencies are not converted: USD and EUR amounts are added as they are.
- A table shows at most 500 rows (with a note giving the real count).
- The second-way recount is skipped for files over 200 MB, database tables and remote files, and for
  growth; those tiles are at most "Query checked".
- Each query has a time limit: 30 s on DuckDB, 120 s on Spark.
- A filter keeps or leaves out values of a text column; it cannot leave out rows by sign (negative
  amounts).
- When a question is asked about part of a longer request (the "cancelled" question), the choice sends
  only that part; the rest has to be asked again.
- A renamed column is not detected by itself: you pick the new field when the dashboard says it is
  broken.
- The edit lock guards against accidents between your own windows; there are no accounts.
- The HTML export is a fixed file: date filters, filters with more than 20 values and the grain switch
  are not in it.
- On Spark the whole dashboard runs on one engine; a time zone other than UTC is refused there. The
  Docker cluster path was not run in Week 7.
- The Power BI export: blank against 0 or "Unknown"; values differing only by capitals block it; cards
  abbreviate; blocked for a time zone other than UTC, growth by group, a date other than the main date
  and a first-N-by-label list; the `DataFolder` parameter has to be set once; checked with one Desktop
  version, through DAX rather than by clicking slicers.
- Phi-4 cannot answer Studio edits (its Azure deployment rejects tool calls); rule-answered requests
  need no model.
