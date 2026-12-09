# Prism: what is done and what is pending

Last updated 10 Dec 2026. This file is a summary. The decisions behind each item are in the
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
- Stage 3 was approved. The security fix came first: the on-disk DuckDB path now allows only the one
  file and its spill folder and turns external access off. A test shows `read_csv`, `read_text`
  and a different Parquet file are refused. Not yet committed; the full test suite is running.

## Pending

### Stage 3: speed and benchmarks (approved 10 Dec 2026, in progress)
| Step | What | Verify by |
|---|---|---|
| 0 | Security fix (written) | Full suite passes, then commit |
| 1 | Measure where a small question's time goes, and the 40 slowest tests | A written breakdown |
| 2 | `benchmarks/` script and baseline: about 10 MB, about 1 GB, and the 15 GB file; each operation per engine; logged to MLflow | Baselines recorded |
| 3 | About 100 known-answer questions; expected answers computed by pandas; tool-choice accuracy and answer accuracy | The set runs in CI |
| 4 | Speed work only where measured: Spark start and idle shutdown, convert uploads to Parquet once, analysis cache, routing rules, streaming | Each kept only if it beats its threshold |
| 5 | Local slowdown guard (not in CI, timings differ) | Fails on a real slowdown |
| 6 | README and docs updated; the stale README line about Spark; tag `v1.3.0` | Both numbers in the README |

Done when: baselines are recorded, the question set runs in CI, and both numbers (speed and answer
accuracy) are in the README.

Six decisions were put to the user. Only "approve Stage 3 and fix the security gap first" has been
answered. Still open, with the planned defaults:
1. Keep the 15 GB file as the "bigger than RAM" tier, or write a roughly 20 GB file.
2. Slowdown guard margin: suggested 1.5 times, local only.
3. Question set: recorded plans in CI, plus a dated live run for the headline number as its own CI job.
4. Speed items and thresholds: suggested Parquet-once if reading is 30% or more of a small
   question, analysis cache if tools take over 1 s, streaming if the model wait is over 3 s.
5. Tag `v1.3.0` at the end (`v1.2.0` was never made).

### Not approved
- **Stage 4, packaging:** a hosted app would hold other people's data and break "data stays local".
  The user called it future work.
- **Stage 5, refresh.**
- **Real-cluster Spark** and the **enterprise-ready version** (accounts, audit, private model,
  shared storage): proposed in `docs/future-work.md`, needs a real cluster to test.

### Open issues
- "5-fold stratified cross-validation" does not apply to regression targets.
- The plan's "Section 11" demo flows and "4 test categories" are not defined in the plan.
- The README line that says Prism picks Spark "when the file would not fit in memory" is out of
  date; DuckDB on disk now does that. Fix in Stage 3 Step 6.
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
