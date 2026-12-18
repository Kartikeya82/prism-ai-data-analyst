# Independent review of Studio Weeks 14-15 (linked tables)

Reviewed 18 Dec 2026 on the branch `worktree-agent-a939f50121963c2b8` (worktree
`.claude/worktrees/agent-a939f50121963c2b8`), brought up to main's `0a25d18`. Not pushed, not tagged. The aim was to
break Weeks 14-15 (lookup tables, relationships, the widened SQL subset, Unknown for unmatched keys, spec version 3,
the Power BI lookup tables and relationships), not to confirm it.

## What was done

- Read `links.py`, `semantics.py` (`source`, the join), `spec.py` (`_link_problems`, `used_tables`, `lookup_field`),
  `invariants.py` (the pandas recount with the join), `profile.py`, `ambiguity.py`, `backend/engines/sql_subset.py`
  (`_linked_from`), the Spark temp views, `orchestration/tools/sql_tool.py` (on-disk DuckDB), and
  `powerbi/package.py`, `tmdl.py`.
- Probed through `/api/studio` on both benchmark datasets with linked customers and products:
  - **Security**: the widened subset with lookups named and not named, aliases made of SQL words, quotes, dots and
    paths; the on-disk DuckDB allowed paths; Spark temp view names. 55 of 73 SQL key words tried as an alias broke
    DuckDB (bug A). No way was found to read a file outside the dataset and its lookups.
  - **Double counting**: a lookup that gains a repeated key after the link was accepted, a stale link, missing,
    differently capitalised, space-padded and numeric-versus-text keys. Every Studio total stayed equal to the
    pandas recount (a repeated key is caught by the join check: "Check failed", 6,010 rows against 6,000).
  - **Unknown**: as a filter value, a cross-filter selection, a drill-through value, a page filter and a tooltip value
    on a lookup field; hierarchies over lookup fields (refused). Every total equal to pandas.
  - **Weeks 10-13 next to links**: every chart and calculation kind of Weeks 10-12 grouped by a lookup field (base,
    Unknown filtered, Unknown selected: all done and checked), undo and redo across link changes, cache keys after
    a lookup file changed. The edit lock and the version 2 migration were not probed beyond the existing tests.
  - **HTML export**: aggregated works and shows Unknown; include-data is refused (422) for a linked dashboard.
  - **60 plain-English requests** with the model switched off that name lookup fields (filters, "only", "exclude",
    pie, share, running total, stacked, matrix, heatmap, donut, treemap, "X by Y", counts, averages, ranks).
- Opened the Power BI exports of three new linked dashboards in Desktop 2.161.851.0 (below), and smaller variants to
  find what Desktop does with blank, empty-text and space-padded keys.

## Bugs found and fixed

Each has a test that failed before its fix and passes after it. Tests: `tests/studio/test_studio_week14_15_review.py`
(and `_spark.py` for A on Spark).

| # | Bug | Fix |
|---|---|---|
| A | **A linked table named like an SQL key word broke every tile.** The join wrote the alias unquoted (`LEFT JOIN order ON ...`); a lookup file called `order.parquet`, `group.csv`, `select.xlsx` and so on (55 of 73 key words tried) gave a DuckDB parser error on every tile that used it | the alias is quoted in the join (`semantics.source`). Checked on DuckDB and local Spark (same totals) |
| B | **A lookup that holds a key twice was exported to Power BI.** The export's own text says a repeated key blocks it, but only keys differing by capitals were looked for; Power BI does not load such a model | `link_reasons` lists repeated keys and refuses the export (409) with them |
| C | **A main column named like a linked field made queries ambiguous.** A main column called `customers_unique.segment` plus a dashboard using another field of the table `customers_unique`: the join brought in a second column of that name and DuckDB refused every query naming it ("Ambiguous reference") | `links.sync` does not give a table an alias that a main column's prefix already uses; the spec refuses a joined table whose field names a main column, with the reason |
| D | **Power BI never finished loading a lookup with a blank key.** Seen in Desktop: a lookup row with no key (a blank on the one side of a relationship) leaves the model loading for ever ("Could not find a PackageSession...") | the export leaves key-less lookup rows out (Studio never matches them: no key equals a missing one) |
| E | **Power BI ignores spaces at the end of text.** Seen in Desktop: `Consumer ` and `Consumer` are one group (two in Studio, 2 mismatches), and keys `C0001` and `C0001 ` never finish loading. Only capitals were looked for | the clash check folds trailing spaces as well as capitals, for lookup values, lookup keys, main keys that would match only that way, and the main table's own text columns |
| F | **A big Parquet file read from disk could not join a CSV (or Excel, JSON) lookup**: the on-disk path read every lookup with `read_parquet` ("No magic bytes") | lookups are loaded as Prism reads them in memory (`typed_table`, at most 20,000 keys) and registered as tables; the allowed paths are now the main file only |
| G | **A request naming a column held by both the main table and a linked table took the main one without asking** ("add a filter for country"); two linked tables with that column did ask | the exact-name match also offers a linked table's column of the same name, so the user is asked. The linked table's key is no longer offered (it repeats the main key, or Unknown); "customer id" now goes to the main column |
| H | **A column dropped from a file broke the Power BI export with a server error.** A column the dashboard does not use dropped from a lookup (or the main file) leaves the dashboard Changed, not Broken, and the export failed with a `KeyError` (500) writing the rows | the export is refused (409) naming the columns and saying to accept the data as it is now; after that it works |

One existing test was changed: `test_studio_linked_engines.py` line 114 expected the unquoted join
(`LEFT JOIN customers_unique ON ...`); it now expects `LEFT JOIN "customers_unique" ON ...` (fix A).

## Bugs found and not fixed

- **Remap renews a lookup's version without checking the link again.** After a lookup gains a repeated key, Remap
  says Compatible and the dashboard stays; its tiles then show "Check failed" (the join check catches it, so no
  wrong number is shown), and the Power BI export is now refused (B). Rechecking the link in remap would change
  what remap does.
- **A dashboard saved with PUT may carry a table and relationship that were never accepted.** It is saved (200);
  its tiles fail the join check ("Check failed", 6,010 against 6,000) when the key is not unique. No wrong number;
  refusing it needs the store's link list in `PUT`.
- **A carried, unused table whose dataset was deleted** leaves the dashboard Broken, and Remap cannot fix it (the
  mapping is for columns, not tables).
- **The Spark temp view name per alias** is fixed per session, as the main `data` view already was: two dashboards
  run at once on local Spark with the same alias for different files could race. Pre-existing for `data`; not
  reproduced.
- **Spark with a CSV lookup** refuses with a message that does not say why (Spark reads Parquet only).
- **Plain English** (model off): many requests over linked fields go to the model ("sales by customer segment",
  "X by Y", counts and averages, numeric lookup fields); "rank countries by total" finds no column (plural);
  "year over year by segment" ignores "by segment" (pre-existing). The rules that do run built no wrong tile.
- **Chips** show the raw field name (`customers_unique.segment`) where the filter bar shows the label.
- **A hierarchy over lookup fields** is refused with "the dataset does not have ..." wording, which reads as if the
  field were missing.
- **The request profile** reads a lookup's current columns, not those the dashboard was saved with.
- **A lookup's new version may not reach an open dashboard**: the page listens for `new_version` events of the
  main dataset only (`StudioPage.tsx`, `dataset_id === datasetId`), so it is told of a new lookup only on the next
  run or reload. From reading the code; not tried in a browser.

## Power BI Desktop

Desktop 2.161.851.0, run by `python -m tests.studio.powerbi.compare` (Desktop was not open before; every copy opened
was closed). Results: `tests/studio/powerbi_results.md`, section "Weeks 14-15".

- `dashboards.py` gained dashboard 12 (sales with linked customers and products: lookup fields as dimensions,
  filters and slicers, Unknown filtered and selected, tiles of several kinds), 13 (two
  pages, a detail page and a tooltip page on lookup fields) and 14 (odd keys: 30 sales rows with an empty-text key,
  lookup rows with no key or an empty key, a lookup file called `order.parquet`). The harness uploads the lookups,
  accepts the links, and reads the model's relationships and columns through DMVs.
- All fourteen dashboards in one run (at `bb5af0d`, with every fix): 538 tile-state comparisons, **0 mismatches**,
  17 known differences. Dashboards 1-11 as in the Week 13 review (430 match, the same 14 known differences, so the
  spacing check of fix E blocks none of them); 12: 61 match, 2 known (a stacked bar's Unknown/Unknown cell is 0 in
  Studio and absent in Power BI); 13: 15 match; 14: 15 match, 1 known (the segment of the key-less lookup row, left
  out by fix D: Studio shows 0, Power BI blank). Screenshots `powerbi/shots/dashboard12*.png` to `dashboard14.png`.
- **Relationships** (read from `$SYSTEM.TMSCHEMA_RELATIONSHIPS`): `customer_id` and `product_id` many to one,
  filtering one direction, active; the date table as before.
- **Unknown** is shown by the calculated column `COALESCE(RELATED(...), "Unknown")` and its totals match Studio's.
  Slicers on lookup fields were compared through DAX on that column, not by clicking them.
- Variants (dashboard 14 with one change each): no odd key, loads; an empty-text key, loads and matches (Power BI
  treats `""` like Studio); a blank key, never loads (fix D); a space-padded key, never loads (fix E); space-padded
  segment values, 2 mismatches (fix E).

## What could not be verified

- **The page in a browser**: `vite.config.ts` fixes the proxy at port 8000 (the user's backend), and no browser tool
  was available. No servers were started.
- **The Spark cluster (Docker) and S3 lookups**: Docker was off; local Spark was run.
- **Clicking slicers and drill-through on lookup fields in Desktop**: the comparison runs the exported measures under
  Studio's filters; the Drill through well with a lookup field was seen only in part.
- **Lookups over 20,000 keys** (refused at link time) and the 200 MB export limit with lookups were not reached.

## Tests run

| Run | Result |
|---|---|
| `tests/studio` without the eight Spark files (at `158d38f`, every fix in) | 803 passed, 2 skipped (data-specific: refunds and the 1,000-product cut exist on the hard data only), 0 failed, 45 min |
| The eight Spark files (`test_studio_spark`, `_advanced_spark`, `_calculations_spark`, `_charts_spark`, `_pages_spark`, `_relationships_spark`, `_week13_review_spark`, `_week14_15_review_spark`), at `158d38f` | 68 passed, 0 failed, 9 min |
| While fixing: the new review tests with `test_studio_linked_spec`, `_linked_powerbi`, `_pages_powerbi`, `_powerbi`, `_linked_ask` | 92 passed |
| While fixing (G): `test_studio_ask`, `_linked_ask`, `_week10_11_review_requests` | 48 passed |
| Frontend (unchanged by this review): `tsc --noEmit -p tsconfig.app.json`, `eslint src`, `vitest run` | exit 0, exit 0, 126 passed in 10 files |
| Power BI Desktop harness, all fourteen dashboards | 0 mismatches (details above) |

The whole-repository suite was not run (by the brief).

## Needs the user's yes

1. **Quoting the linked table's name** in the join (A), and the changed assertion in `test_studio_linked_engines.py`.
2. **Refusing a spec whose joined table has a field named like a main column**, and `links.sync` skipping aliases
   that a main column's prefix uses (C).
3. **The export blocks text that differs only by spaces at the end**, in the main table too (E). This changes what
   Weeks 9-13 exports allow: a dataset with `North` and `North ` was exported before and is refused now.
4. **Key-less lookup rows are left out of the Power BI file** (D).
5. **The on-disk path loads lookups into memory** as Prism types them (F).
6. **The plain-English edit asks** between a main column and a linked column of one name, and no longer offers a
   linked table's key (G).
7. **The export is refused when a column the dashboard was saved with is gone** (H), until the data is accepted.
8. The not-fixed items above, notably rechecking links in remap and in `PUT`, and telling the page of a lookup's new
   version.
