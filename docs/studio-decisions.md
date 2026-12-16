# Prism Studio: decisions

Plan: `Implementation Plan Prism Studio.pdf` (16 Dec 2026), 15 weeks, `v1.5.0` to `v1.8.0`. It refers to a
"Studio add-on plan" for the design decisions; that document is not in this repository, so the rules
below that the plan leaves to it were chosen here and are listed so they can be checked.

## Week 1: the prototype gate (approved 16 Dec 2026)

### Result

The five gate tests pass on both benchmark datasets (`tests/studio/test_studio_gate.py`), so Week 2 may
start. Expected values come from the raw file with pandas, never from Studio. Two of the tests were
checked by breaking the code on purpose (a date range that stops a day early; null regions left
out): each fails, the second on the hard dataset only.

### Where the plan and the repository differ

| Plan | Built | Why |
|---|---|---|
| `backend/registry/` extended with version IDs and schemas | `version_id()` in `backend/data/registry.py`; the schema snapshot is kept in each dashboard's spec | The registry is one file here, not a folder. The ID is a fingerprint of the file (size and modified time), so it changes when the data does and only then. No registry table was added. |
| `frontend/studio/` | `frontend/src/studio/` | The frontend's source folder is `src`. |
| "Speed work from Stage 3: Parquet on upload" before Week 1 | Not there (only Excel sheets are converted) | Stage 3 skipped it because reading was 0.05 s of a 1.6 s answer. Nothing in Week 1 needs it; Week 6's 1 GB timings may. |
| Week 1 endpoint list says load returns an "edit lock" | Not returned | The lock is a Week 4 task. |
| `store.py` is Week 4 | Save and load only, now | The Week 1 endpoints need somewhere to keep a dashboard. History and undo stay in Week 4. |
| `starter.py` is Week 5 | `minimal()`: a total, a breakdown by the first category column, a filter on it | The bare page needs a dashboard to show. Week 5 grows it to 4 to 6 tiles. |
| Existing suite "701 tests" | 878 passed before Week 1 | Counted since then. |

### Choices the plan did not settle

- **Nulls are shown as "Unknown"** (the plan's null policy). The word is a constant. A real value
  spelt "Unknown" in the data would merge with the nulls; this is not handled yet.
- **A run is a background thread** that fills in tiles as they finish; the page polls
  `GET /runs/{id}`. Tiles run one after another. Planning, limits and cancelling are Week 4.
- **Check levels.** A tile is "Spec checked" (no check applied), "Query checked" (its checks passed) or
  "Check failed". Nothing is "Verified" until Week 4's recount on a separate path.
- **Two checks only:** a breakdown adds up to its total; filtering does not add to a measure whose rows
  are never negative. The second does not apply to a sum over a column with negative values, so on the
  hard dataset (refunds) it is skipped, not passed. A bar longer than the 1,000-row result limit skips
  the first for the same reason.
- **Each bar tile and each filtered KPI tile costs one extra query** for its check. Week 4's planner
  removes the duplicates.
- **Refusals** come back as `{"detail": one sentence, "reasons": [each sentence]}`, status 422 for a
  bad spec or state, 409 for a dashboard whose data no longer fits.
- **Compatibility:** Broken when a column the dashboard uses is gone or changed type; Changed when the
  columns differ in any other way; Compatible otherwise.
- **Filters apply to every tile** for now; binding a date filter to one date field is Week 3.
- **The filter's choices on the bare page** are the groups of the first unfiltered run of the bar, as
  there is no options endpoint yet. Week 3's filter bar needs one.
- **No chart library on the bare page**: bars are buttons. Week 2 uses the existing chart library.

### The benchmark datasets

`benchmarks/studio_data.py` makes both from a fixed seed (`python -m benchmarks.studio_data`); the
files are committed (315 KB and 757 KB). Hard: 31,000 rows, 1,000 exact duplicates, 4,888 nulls,
1,759 refunds, two currencies, 5,187 products, three date columns, null and misspelt regions
(`north`, `Nrth`, ` West`, `Wst`, `Estt`, `SOUTH`). Duplicates are counted like any other rows.
