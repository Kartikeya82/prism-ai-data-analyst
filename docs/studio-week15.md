# Studio Week 15: linked tables in dashboards, engines and export

Week 14 let a user accept a many-to-one link between two datasets. Week 15 makes a
dashboard use it: a lookup table's text columns can be a chart dimension, a filter or a
page field, on DuckDB, local Spark and in the Power BI export, with the same numbers.

## What was built

- **Spec version 3.** `Spec` gains `tables` (alias, dataset id, dataset version, columns)
  and `relationships` (main column, lookup alias, lookup key). Lookup fields are written
  `alias.column`. `migrations.py` moves a version 2 spec to 3 with empty lists, so old specs
  and every old snapshot behave exactly as before. Accepted, non-stale store links are
  copied into the spec on create, on save or patch, and by `POST /api/studio/dashboards/{id}/links`
  (called by the relationship editor after an accept). A link that went stale is skipped and
  the reason is returned. The dashboard keeps its own copy if the decision is undone later.
- **One SQL text.** `semantics.source(spec)` is `data`, or `data LEFT JOIN alias ON "main_key" = "alias.key"`
  for every table the spec actually uses (a dimension, filter or page names one of its
  fields). Links that are carried but unused cost nothing and are not exported. Every query
  builder (including the chart modules) takes its `FROM` from `source`.
- **Flat names.** Every lookup column is renamed `alias.column` before it is exposed, so
  lookup and main columns can never clash and each builder quotes `alias.column` as one
  identifier. A main column with the same dotted name wins.
- **Unmatched rows.** A main row with no match, or whose lookup value is empty, shows as
  `Unknown`, counted like any other group. A filter on a lookup field reaches the main rows
  through the join, and `Unknown` reaches the orphans. Nothing is counted twice, because the
  join is many-to-one and a check enforces it (below).
- **Checks.** "Linked tables keep every row once" (`invariants.join_keeps_rows`) is added to
  every tile of a spec with used tables: it compares the joined row count with the main row
  count. A lookup that gained a duplicate key after the link was accepted fails it.
  The pandas recount of a linked tile merges the tables in pandas
  (`validate="many_to_one"`) and recounts there, so a linked tile can reach "Verified".
  The DuckDB in-memory recount (`run_frame`) is skipped for joins; the pandas one replaces it.
- **Compatibility.** `compat.check` covers every table. A lookup that was deleted gives
  "Broken", a missing column "Broken", a changed version with the same columns "Changed". The
  result carries a `tables` list only when the spec has tables, so old results are unchanged.
- **Plain English.** The profile used by the rules and the model includes the lookup text
  columns as `alias.column`. "sales by customer segment" resolves across the link. When two
  links offer the same column name, Studio asks "Which do you mean?" with one choice per table.
  Known requests are in `benchmarks/studio_requests.py` (`LINKED`, `LINKED_TWO`).
- **Power BI.** One table per used lookup (an M partition reading `DataFolder & "alias.parquet"`),
  a single-direction many-to-one relationship from the main key. See below.
- **Frontend.** A "Fields from linked tables" section under the field list with Add filter and
  Add bar chart buttons, linked fields labelled with their table ("segment · customers") in
  the filter bar. Vitest tests in `frontend/src/studio/fieldNames.test.tsx`.

## How lookup tables are exposed to each engine

| Engine | What the lookup becomes |
|---|---|
| DuckDB, in memory | A table named `alias` in the query's own connection, created from the lookup's typed frame with columns renamed `alias.col`. |
| DuckDB, on disk (large Parquet) | A view over the lookup's Parquet file with the same renamed columns; the file's folder is added to the sandbox's allowed paths. |
| Local Spark | The lookup Parquet is registered as a temporary view named `alias`, exactly as the main file is registered as `data`, with `toDF("alias.col", ...)`. The query text is the same text DuckDB runs. |
| Docker Spark cluster (Spark Connect, S3) | **Not run.** The same registration code runs, with each lookup's path resolved like the main file's. A lookup that is a local file gets the same "the cluster cannot see files on this computer" error as a local main file; a lookup registered as an `.s3` address would be read from the object store, but no one has tried it. See "Needs the user's yes". |
| Pandas recount | Main frame merged with each lookup frame, columns renamed `alias.col`. |

Cache keys include each lookup's file and version, so a changed lookup never serves an old answer.

## The SQL subset change (`backend/engines/sql_subset.py`)

Spark never receives translated SQL; `sql_subset.check` refuses what could differ between
engines. It is widened minimally. `check(query, nullable, lookups=None)`:

- With `lookups=None` (every existing caller) the old rules apply unchanged, including the old
  self-join rule on `data`.
- With a frozenset of alias names, the query may contain only `data`, then
  `LEFT JOIN <a named lookup>` (a REGULAR join, no `USING`, no alias, no schema, each lookup
  at most once) on a single equality of two plain column references, exactly one of which
  starts with `alias.`. Chains, right, full, cross, natural and inner joins, subqueries on the
  lookup, other tables, and anything else are `Unsupported`.
- `duckdb_runner.lookup_alias` independently refuses an alias that is not
  `^[a-z][a-z0-9_]{0,39}$` or is `data`. The sandbox's file allow-list is only extended with the
  named lookups' files.

Tests prove roughly twenty refusals (right, full, cross, inner, natural, USING, chained, aliased,
unknown table, self join in strict mode, subquery, schema-qualified, and sandbox escapes).

## Power BI

- Each used lookup is a table `alias`, and the relationship is `data[main key]` to `alias[key]`,
  many-to-one, single direction (TMDL defaults, written explicitly).
- Orphans must show as Unknown in Power BI as well. The simplest approach that keeps the PBIR
  untouched: the main table gets a calculated column
  `'alias.col' = COALESCE(RELATED('alias'[col]), "Unknown")` for each used lookup field, and
  visuals and slicers bind to that column. `pbir.py` is not changed. `RELATED` returns blank
  for an orphan, and `COALESCE` makes it `Unknown`, like the SQL.
- `dax_map.check` blocks what cannot be exported, with a listed reason: a linked table whose
  alias is `date` or `data` (it would collide with the tables the export makes), plus the
  existing blocks.
- `package.link_reasons` blocks an export when lookup field values differ only by capitals
  (Power BI would merge them), when lookup keys or main keys match only if capitals are ignored,
  when a linked dataset is not a local file, or when the total exceeds 200 MB.
- All files pass the pinned schemas (tests run them).
- **Not verified**: Power BI Desktop has not been run on a linked export. The model and DAX are
  generated and schema-checked, and tests check the tables, relationships and DAX
  text, but no one has compared values inside Desktop. That is for the tester.

## Tests

| File | What it covers |
|---|---|
| `tests/studio/test_studio_linked.py` | Linked totals equal a pandas join, duplicate C0007 refused, orphans Unknown and counted, lookup filters reach the right rows, old specs unchanged, recount and the join check, all on clean and hard data. |
| `tests/studio/test_studio_linked_engines.py` | The SQL subset (allowed shape, refusals, legacy rules), sandbox and alias refusals, the on-disk path against the in-memory path, and local Spark against DuckDB on the same linked dashboard. |
| `tests/studio/test_studio_linked_powerbi.py` | Model and DAX text, relationships, calculated columns, blocks and their reasons, schema validation. |
| `tests/studio/test_studio_linked_ask.py` | Plain-English requests across a link, the which-table question, benchmark requests. |
| `tests/studio/test_studio_linked_spec.py` | Spec v3, migration from 2, link sync and stale links, compatibility per table, the links endpoint, remap, the `date` alias block. |
| `tests/studio/test_studio_linked_orders.py` | The orders data (clean and hard) with a lookup built from its own regions; dashboards with no link read `data` only. |
| `frontend/src/studio/fieldNames.test.tsx` | Linked-field labels, ordering, operators. |

The exact commands and results are in the hand-off report.

## Not verified

- Power BI Desktop on a linked export (values, Unknown display, slicers).
- A browser click-through of the linked-fields section and the filter bar.
- The Docker Spark cluster reading lookups from S3.
- The on-disk DuckDB path was tested by direct calls and by parity with the in-memory path, but
  not by a dataset large enough to trigger it naturally.
- The full repository suite (by instruction, not run here).

## Needs the user's yes

1. **Spec version 3** stores copies of accepted links. Links are copied on create, save and
   patch and by `POST /links`; stale ones are skipped, not repaired. A dashboard keeps its copy
   if the decision is undone.
2. **Text columns only.** A lookup field can be a dimension, category filter or page field. It
   cannot be a measure, a hierarchy level, a date or a numeric filter. Said in the spec
   validation sentences.
3. **All used tables are joined in every query.** A table is used if any dimension, filter or
   page names one of its fields, and then every tile joins it, for the same numbers everywhere.
4. **`Unknown` covers two cases**: no matching row, and a matching row whose value is empty.
5. **SQL subset widening.** Strict mode applies only when lookups are named; the legacy self-join
   rule is kept for every other caller.
6. **Spark: Parquet only, local Spark only.** The Docker cluster path is not run. A lookup
   that is a local file fails there with the cluster's usual "cannot see files on this computer"
   error (a Failed tile with Retry or Switch to DuckDB); an S3-registered lookup is untested.
7. **HTML export** with `include_data` is refused when a linked table is used (the data would
   have to carry the lookups). The aggregated export works.
8. **Power BI** uses a calculated column per lookup field (visuals bind to it), blocks on case
   clashes in lookup values or keys, blocks aliases `date` and `data`, and limits the total size
   to 200 MB.
9. **Aliases** come from the lookup's file name; a second link to the same dataset becomes
   `name_2`.
10. **Plain English ids**: `rules._id` replaces `.` with `_` in generated ids, which also applies
    to a main column whose name contains a dot.
11. **Ask profile**: lookup columns get `missing >= 1` so the rules always offer the Unknown group.
12. **A lookup whose version changed** gives "Changed" in compatibility, even with the same columns.
13. **Edited existing tests**: `tests/studio/test_studio_pages.py` asserted `spec_version == 2`; the
    two assertions now say 3.
14. **Shared files touched** (small, additive): `spec.py`, `pages.py` (`_column_kinds`),
    `semantics.py`, `runner.py`, `api.py`, `remap.py`, `compat.py`, `pbir.py` untouched.
