# Prism: what is done and what is pending

Last updated 18 Dec 2026. This file is a summary. The decisions behind each item are in the
`docs/*-decisions.md` and `docs/v4-amendments.md` files named below.

## What Prism is

An AI data analyst. You load a file (or point at a database), ask a question in plain English, and
get an answer with four parts: the finding, the method and why it was chosen, the code, and a
validation indicator. The model does not write analysis code. It picks from a fixed catalogue of
about twenty tested tools. The one exception is one read-only `SELECT` for totals, filters and
rankings, which is checked before it runs. Statistical methods are chosen by rules, and a second
implementation recomputes the figures. Data stays local. See `README.md` and `docs/architecture.md`.

## Done

### Before code
- Pre-code steps 1 to 10 written; the model providers (Groq, Gemini, OpenRouter, Azure Phi-4) were
  tested; CI passes on GitHub.

### Phase 1, Weeks 1 to 5: the core
- React + Vite + TypeScript frontend and FastAPI backend (`DESIGN.md` holds the design system). A
  landing page at `/`, the workspace at `/app`.
- Upload, rule-based column type detection, SQLite registry, preview.
- Questions in plain English become one checked read-only SQL query, with method citation and a
  pandas recount. Questions on a SQLite table. Decisions: `docs/phase1-decisions.md`.

### Phase 2, Weeks 6 to 9: analysis
- Describe, outliers, correlation, distribution and categorical tools, each with an independent
  verifier. Charts chosen by rule and checked against the data. A full EDA report with per-section
  checks and a one-file HTML download. Decisions: `docs/phase2-decisions.md`.
- Added on request: "why did you use that method?" answered by rule; fewer model calls (strict
  routing, rule-written findings, caching); chats saved locally with search; "Did you mean ...?"
  suggestions.

### Phase 3, Weeks 10 to 16: preparation and modelling
- Cleaning, encoding, scaling and features, each applied only after you approve the step.
- Hypothesis tests, regression, classifiers and regressors compared by cross-validation, feature
  importance and SHAP, k-means clustering. Decisions: `docs/phase3-decisions.md`.

### Phase 4, Weeks 17 to 23: tracking and live data
- MLflow logging and run comparison, folder watcher, API poller, Kafka producer, Spark consumer to
  Delta, live stream panel. Decisions: `docs/phase4-decisions.md`.

### Phase 5, Weeks 24 to 27: delivery
- One-file HTML report for any answer, three demo flows (`docs/demo-script.md`), README and
  architecture document, a recorded walkthrough video in `brag-output/` (not committed). Decisions:
  `docs/phase5-decisions.md`.

### Plan v3, Extended Features and Quality Fixes (priorities 1 to 4)
- Backend freeze, near-miss and validation fixes, refusals ("Outside what this data can show"),
  multi-file and Excel sheets with joins, forecasting (Holt-Winters, ARIMA) and time-series tests,
  PostgreSQL questions on a 500-row sample. Decisions: `docs/v3-amendments.md`.

### Plan v4, Scale and Delivery
- **Stage 0 (release):** history scanned for secrets (clean), tags `v1.0.0` and `v1.0.1`.
- **Stage 1:** engine interface (`backend/engines/`) and memory-aware ML (stratified sampling by
  DuckDB when the data will not fit, learning curves, most recent rows for forecasts).
- **Stage 2 (tagged `v1.1.0`):**
  - Spark backend for SQL and classifiers on Parquet; every answer says which engine ran and why;
    queries are never translated, and ones that could differ are refused.
  - Parquet files too big to upload can be opened by path (a card in the app).
  - Over-memory Parquet SQL goes to DuckDB on disk by default; "Run on Spark" is the opt-in.
  - A result cache, and a "Took X" line under each answer.
  - A real 15 GB, 3.5-billion-row file was tested: DuckDB 16 s, Spark with 8 cores 102 s, same
    answers.
  - Plain-English rewording, "What this means" notes, report routing, and model findings whose
    numbers are checked against the result.
  - Docker `spark` profile with a small cluster (SQL only, a demo on one computer).
  - Decisions: `docs/v4-amendments.md`.
- **Future work written down** (not approved): `docs/future-work.md`.

### Today (10 Dec 2026)
- Stage 3 was approved and built (below).

## Stage 3: speed and benchmarks (built 10 Dec 2026)

- Security fix: on-disk SQL can read only the queried file (committed, `fe85e20`).
- Benchmarks on 10 MB, 1 GB and 15 GB files; baseline in `benchmarks/baseline.json` and MLflow.
- 92 known-answer questions: tool choice 92 of 92, answers 91 of 92 (live, 10 Dec 2026); CI replays
  them. Both numbers and the speed table are in the README.
- A result cache for every analysis tool, idle shutdown of local Spark, a local slowdown guard.
- Details and the speed items not built: `docs/v4-amendments.md`.

## Prism Studio (started 16 Dec 2026)

Stages 4 and 5 are on hold; the user moved to the Studio plan (15 weeks, `v1.5.0` to `v1.8.0`).
- **Week 1, the prototype gate: built.** Spec, semantic layer, filter state, checks, compatibility,
  five endpoints, a bare `/studio` page, two benchmark datasets. The five gate tests pass on both
  datasets. Decisions and differences from the plan: `docs/studio-decisions.md`.
- **Weeks 2 to 5: built** (approved with Weeks 5 to 8, 16 Dec 2026): all measures and four tile types, filters and
  cross-filtering, then checks with an independent recount, a query planner, run limits and cancel, undo
  history, the edit lock, dataset events and field remapping, then plain-English edits (rules first, the model
  second, questions when a request is ambiguous). Weeks 6 to 8 are approved; the full suite runs once at
  the end of Week 8. Week 9 (Power BI check in Desktop: 0 mismatches, see tests/studio/powerbi_results.md) is built.
- **17 Dec 2026:** UI changes on request (calendar and searchable filter drop-downs, titles follow the grain, an
  opening animation, a fix for a blank page when a tile changed type); full suite 1193 passed, 5 skipped, 0 failed.
  Out of scope: `docs/future-work.md`. Manual test guide: `docs/studio-manual-testing.md`.
- **Weeks 10 to 15: built** (18 Dec 2026, each reviewed by a separate tester; nothing pushed or tagged):
  calculations (year over year, month over month, previous period, year to date, percent of total, running total,
  rank), 11 intermediate and 8 advanced chart kinds, pages with hierarchies, drill-through and tooltips (spec
  version 2), relationships between datasets and linked tables in dashboards, on both engines and in the Power BI
  export (spec version 3). Decisions per week: `docs/studio-week10.md` to `studio-week15.md`; reviews:
  `docs/studio-review-week10-12.md`, `-week13.md`, `-week14-15.md` (37 bugs fixed in all). Power BI Desktop
  2.161.851.0: 14 dashboards, 538 comparisons, 0 mismatches, 17 known differences. Full suite on 18 Dec 2026:
  1769 passed, 7 skipped, 3 deselected, 0 failed; frontend tsc and eslint clean, vitest 126 passed. Not checked:
  a browser click-through of the new tiles, pages and relationship editor, the Docker Spark cluster with S3,
  and slicers and drill-through clicked in Desktop. The Studio plan has no weeks after 15.

## Pending

### Waiting for the user
1. A warm spare process, to remove about 0.8 s from every answer (touches the sandbox; not in the plan).
2. A classifier on an over-memory Parquet file goes to Spark with no time limit, and took 818 s on
   10 MB against pandas' 65 s. Send such files to pandas on a sample instead?
3. The Studio add-on plan, which the Studio plan refers to for its design rules.

### Not approved
- **Stage 4, packaging:** a hosted app would hold other people's data and break "data stays local".
  The user called it future work.
- **Stage 5, refresh.**
- **Real-cluster Spark** and the **enterprise-ready version** (accounts, audit, private model,
  shared storage): proposed in `docs/future-work.md`, needs a real cluster to test.

### Open issues
- "5-fold stratified cross-validation" does not apply to regression targets.
- The plan's "Section 11" demo flows and "4 test categories" are not defined in the plan.
- The walkthrough video predates Plan v3 and later work.
- Manual test of Plan v3 priorities by the user is pending.
- The gap in the pandas recount: on-disk answers are marked "Not recounted".

## Rules that always apply
Ask before each phase or stage and when confused. Plan with Opus, build with Sonnet. Commit after the
full suite passes; push only when the user says so. Never commit `.env` or keys. Data stays local;
database connections are read-only.

## Run it
- Backend, from the repository root: `uvicorn backend.main:app --reload`
- Tests: `.venv/Scripts/python -m pytest -rxXs`
- Database tests need `PRISM_TEST_PG_DSN` (`docker compose --profile pg up -d postgres`).
- Big-file settings in `.env`: `PRISM_SPARK_CORES`, `PRISM_SPARK_MEMORY`, `PRISM_SPARK_SECONDS`.
