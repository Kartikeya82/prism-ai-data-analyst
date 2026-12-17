# Prism Studio Week 14: relationships (the first half of Linked Tables)

Built 18 Dec 2026 on the branch `worktree-agent-ae123e25542467ac7`, from main's `a715018` (Week 13 merged). Not
pushed, not tagged. Week 15 (the semantic layer) is not started.

## What was built

**Benchmark** (`benchmarks/studio_linked/`, Parquet, seeded, regenerated with `python -m benchmarks.studio_linked`):
`sales` (6,000 rows; `customer_id` text, `product_id` whole number), `customers` (501 rows for 500 customers: **C0007 is
on two rows**, with different segments), `customers_unique` (the same without the second C0007, so a link can be
accepted), `products` (60 rows). Orphans are put in by construction: 150 sales rows name one of 20 customers who are not
in the table (C9001 to C9020), 40 sales rows have no customer id, 90 name one of 5 products that do not exist (901 to
905). `expected.py` works the answers out with pandas only (`duplicate_keys`, `orphans`, `totals`).

**`backend/studio/relationships.py`.**
- `suggest(main, lookups)`: a pair of columns with the same name (capitals, spaces and punctuation ignored) and the
  same kind (text or whole numbers) where the lookup column is nearly unique (90% of its values different), so a shared
  label such as `country` is not proposed. Each is checked; a link with no key in common is dropped; one that would
  double-count is shown, refused.
- `check(main, lookup, measure?)`: refuses a link of a dataset to itself, a date or boolean column, columns of
  different kinds, fractions in a key, an empty lookup, more than 20,000 lookup keys, and **any lookup that holds a key
  more than once** (the duplicate keys are listed: 20 at most, the sentence names 5, `more` and `total` say the rest;
  the scan stops at 10,000 and then says `at_least`). It answers many-to-one, or one-to-one when the main key is unique
  too. A link where the *other* table would be the lookup is refused, with the same sentence (one-to-many).
- Orphans: rows of the main table with no match (a key not in the lookup, or no key) are counted, `unknown`,
  `missing_key`, `unmatched_key_rows`, the orphan keys with their rows (20 at most, `key_total` and `more`), shown as
  `"Unknown"`. `matched`, `unknown` and `total` are three separate aggregates, and `adds_up` says they add up; with a
  `measure` (a number column of the main table) its sum is split the same way (`totals`).
- Pure rules for Week 15: `filters_flow` (only lookup to main over an accepted link), `filtering_columns` (the lookup
  columns that can filter a main table), `reached_rows` (pandas: the main rows a lookup filter keeps; "Unknown" reaches
  orphans, rows with no key and lookup rows with no value). This is the meaning the Week 15 join must reproduce.

**SQL.** Every query asks one dataset one question, in one text for DuckDB and Spark, inside `sql_subset.py`: a profile
(rows, keys, different keys, fractions), the duplicate keys, the distinct lookup keys, and, on the main dataset, the
orphan counts and orphan keys with the lookup's keys written in as an `IN (...)` list. No query reads two tables, and
nothing was added to the subset. A whole-number key is cast `CAST(CAST(x AS BIGINT) AS STRING)` so 5 and 5.0 are one key.

**Store** (`store.py`, additive): a table `studio_relationships` in `.prism/prism.db`, one row per link (unique on the
two columns), with `status` (accepted or rejected), the cardinality, the version of each dataset when it was decided,
and the orphan counts. It is not part of any dashboard spec, so **the spec stays version 2, there is no migration, and
the stored-spec tests are untouched**. A second decision about the same link replaces the first.

**API** (`/api/studio`): `POST /relationships/check` (nothing saved), `POST /relationships/suggest`
(`main_dataset_id`, optional `lookup_dataset_ids`, default every other dataset; each suggestion carries its check and
`decision`: proposed, accepted or rejected), `POST /relationships` (accept: checked again on the server; a refusal is
422 with `reasons` and the full `check`, nothing is saved; 201 with the record), `POST /relationships/reject`,
`GET /relationships?dataset_id=` (found from either end; `stale` when either dataset has a new version since the
decision, `missing` when one is gone), `DELETE /relationships/{id}`.

**Frontend** (`RelationshipEditor.tsx`): a "Linked tables" section under the hierarchies. It asks for proposals when
opened. Each card shows `sales.customer_id -> customers.customer_id`, the refusal reason, the duplicate keys, the orphan
counts as Unknown, and Confirm link (disabled when refused), Reject link, Undo decision. `RelationshipList` is the pure
part, covered by render tests.

## Design for Week 15 to build on

- The link record is keyed by two datasets and two columns and holds the dataset versions it was checked on. Week 15's
  spec version 3 should hold `tables: [{alias, dataset_id, version}]` and `relationships: [{main: "sales.customer_id",
  lookup: "customers.customer_id"}]`, copied from the accepted records when a dashboard is saved, so a saved dashboard
  carries its own links and versions (compat.py then checks every table). The store table is the place a link is
  decided; the spec is the place it is used.
- `filters_flow`, `filtering_columns` and `reached_rows` are the contract for the planner: a lookup filter keeps the main
  rows whose key names a matching lookup row; "Unknown" keeps the orphans. The planner join must be a LEFT join from the
  main table (so no main row is lost) with the lookup grouped by its unique key (so none is doubled); the orphan
  counts in `check` are the numbers its totals must reproduce.
- The `IN (...)` list is a way to ask without a join; the Spark subset allows a join of `data` with itself only, so the
  Week 15 join across two datasets needs the subset or the engine layer widened (for instance by a view per dataset).
  That is a decision for Week 15, not made here.
- A chain (sales to customers to regions) is not read: `filters_flow` follows one link.

## Tests

- `tests/studio/test_studio_relationships.py` (30): the benchmark's faults against pandas, suggestions (names and
  uniqueness, a shared label not proposed, a name with no key in common not proposed, the duplicate shown refused),
  many-to-one only (one-to-many, many-to-many and self links refused, one-to-one accepted), the duplicate C0007 caught
  and the link refused with its key, nothing saved, the duplicate list capped with `more`, orphan counts and orphan
  keys equal to pandas, `matched + unknown == total` for rows and for a measure on both links, refusals of unreadable
  links, accept, reject, undo, stale after a dataset changes, and the pure rules.
- `tests/studio/test_studio_relationships_spark.py`: every link query passes `sql_subset.check`; local Spark and DuckDB
  give the same duplicates, orphans, keys and totals for the refused link and both sound ones.
- `frontend/src/studio/relationships.test.tsx` (4).

## What is not verified

- The editor was not clicked through in a browser (render tests only). The running backend on port 8000 is the main
  checkout's and lacks the routes.
- Spark: local only; the Docker cluster path was not run.
- A lookup larger than 20,000 keys is refused (tested by reading, not by a 20,000-key dataset).
- Not run: the Power BI Desktop harness (nothing in Power BI changed this week).
- The whole repository suite was not run, by instruction.

## Needs the user's yes

1. **Links live in the store, not in the spec**, so the spec stays version 2 with no migration. Week 15 copies accepted
   links into the spec (version 3).
2. **A key must be text or whole numbers**, of the same kind on both sides; a date, boolean or fractional column is
   refused. A text key and a number key do not match even when they look alike ("1001" and 1001).
3. **One-to-one is accepted** (a many-to-one whose main side happens to hold each key once). The plan says
   many-to-one; the conservative reading would refuse it. It cannot double-count.
4. **Suggestion rule**: the same name after dropping capitals and punctuation, the same kind, 90% or more different
   values in the lookup column, and at least one key in common. `customer_id` against `id`, or `cust` against
   `customer`, is not proposed.
5. **Limits**: 20,000 lookup keys per link (they are written into a query); 20 keys listed (5 in the sentence); the
   duplicate count stops at 10,000 (`at_least`); 20 links checked per suggestion.
6. **A link whose lookup holds a key twice is refused even when the main side is the unique one** (that is the same
   pair read backwards); the sentence says Prism links many-to-one only. Prism does not offer to swap the tables.
7. **"Unknown" semantics**: a main row with no key, or a key with no lookup row, is Unknown; a lookup row with no value
   in the filtered column also counts as Unknown. Not yet used by a dashboard.
8. **A decision goes stale when a dataset's version changes** and is only marked (`stale`); it is not re-checked or
   removed automatically. A rejected link is remembered until its decision is undone.
9. **Filters flow lookup to main only**, one link at a time (no chains, no main-to-lookup, no filter in both directions).
10. **Accepting needs no dashboard and no edit lock**; a link is global to the two datasets. The editor is read-write in
    every window (the dashboard's edit lock is not consulted); it is disabled only when the dashboard is read-only
    or broken.
11. The editor proposes from the main dataset of the open dashboard only; there is no screen to link two other
    datasets, and no manual choice of a column pair (only names that match are proposed).
12. `store.py`, `api.py`, `types.ts` and `StudioPage.tsx` were touched additively (a table, routes, types, one
    component line).
