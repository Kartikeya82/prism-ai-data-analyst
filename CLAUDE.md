# CLAUDE.md

Prism: an AI Data Analyst. A user uploads local data, asks questions in natural language,
and gets validated results with a method citation.

Source of truth: `Implementation Plan v3 Extended Features & Quality Fixes.pdf` (user's instruction,
8 Dec 2026; referred to below as "the plan"). It keeps the earlier phases, so
`Implementation Plan AI Data Analyst.pdf` and the v2 PDF still describe what it does not change.
`docs/v3-amendments.md` (agreed 8 Dec 2026) overrides the v3 PDF where they differ.

## Approval rules (always apply)

1. **Ask before starting any phase.** This includes the "Before You Write Code" steps and
   Phases 1-4. State what the phase will do and its success criteria, then wait for an
   explicit yes. Approval for one phase does not carry over to the next.
2. **Ask for approval whenever confused.** If a requirement is unclear, contradictory,
   outdated, or has more than one reasonable reading, stop, name the problem, give a
   recommendation, and wait. Do not pick silently.
3. **Ask before deviating from the plan**: different library, model, file layout, or scope.

## Model usage

Do planning with an Opus agent (`model: opus`). Do everything else in Sonnet.

## Karpathy guidelines

Invoke the `andrej-karpathy-skills:karpathy-guidelines` skill before writing, reviewing,
or refactoring code.

1. **Think before coding.** State assumptions. Surface tradeoffs. Push back when a simpler
   approach exists.
2. **Simplicity first.** Minimum code that solves the problem. No speculative features,
   single-use abstractions, unrequested configurability, or handling of impossible errors.
3. **Surgical changes.** Touch only what the task requires. Match existing style. Remove
   only orphans your own change created; mention other dead code, don't delete it.
4. **Goal-driven execution.** Turn each task into a verifiable check, and loop until it
   passes. For multi-step work, list each step with its verification.

## Architecture

- Browser-based: React (Vite, TypeScript, Tailwind) frontend and FastAPI backend as
  separate processes. (Confirmed by the user, 5 Dec 2026. Follow the plan.)
- Orchestration: LangGraph, with a restricted tool catalogue. No LLM code generation.
- Data: DuckDB, Pandas, SQLite registry. Charts: Plotly JSON rendered by react-plotly.js.

```
frontend/  backend/  orchestration/  tests/  docs/  data/  scripts/
```

## Models

- Tier 3 (explanation): `openai/gpt-oss-120b` on Groq (user's choice, 6 Dec 2026, after Gemini's
  free tier proved to allow 20 requests a day). `gemini-3.6-flash` remains an option.
- Tier 2 (tool selection): `openai/gpt-oss-120b` on Groq.
- Groq limits for `openai/gpt-oss-120b`, from the account's limits page (6 Dec 2026): 30 requests
  a minute, 1,000 a day, 8,000 tokens a minute, 200,000 a day. Both tiers share them.
- OpenRouter is also available as a provider; select it in `.env`. Free models only (names
  ending in `:free`), by the user's instruction; the code refuses others.
- Azure (`azure` provider, user's request, 6 Dec 2026): Phi-4 through `AZURE_PHI4_ENDPOINT` and
  `AZURE_PHI4_KEY`. It rejected tool calls when tested, so it can serve Tier 3 only.
- All providers are called with the `openai` SDK on their OpenAI-compatible endpoints.

## Project rules

- All model calls go through `complete()` in `orchestration/llm/provider.py`. Never call a
  provider client directly. Provider and model come from `.env`, unless the user picks a model they added in the header's Model menu (user's request, 6 Dec 2026; kept in `.prism/models.json`, keys never sent to the browser; each is tested with one small call before use; OpenRouter stays free-only).
- Define the tool interface (name, description, input/output TypedDicts, callable) before
  implementing a tool.
- Every response has: Finding, Method citation, Code block, Validation indicator.
- Numerical outputs are cross-checked by an independent verifier.
- Statistical method selection and column type detection are rule-based, not LLM-based.
- Always show p-value, effect size, and sample size with any significance claim.
- Data stays local. Database connections are read-only. Never commit `.env` or API keys.
- A phase is done only when its "Done when" check in the plan passes, verified by running it.

## Open issues in the plan (resolve with the user before the affected step)

| Issue | Affects |
|---|---|
| Gemini free tier allows 20 `gemini-3.6-flash` requests per day (seen 6 Dec 2026). Beyond that, answers show no worded finding. No longer the default. | If Tier 3 is moved back |
| "5-fold stratified cross-validation" does not apply to regression targets. | Week 14 |
| "Section 11 of the master plan" (demo flows) and the "4 test categories" are not defined in the plan. The master plan is not in this folder. | Week 18 |

## Status

Pre-code steps 1-10 are written (approved 5 Dec 2026). Step 5 passed for Groq and Gemini on 6 Dec 2026.
CI passed on GitHub (private repo `Kartikeya82/prism-ai-data-analyst`): the pre-code stage is
complete. Ask before pushing.
Phase 1 Week 1 approved 6 Dec 2026 and built. The first design (calibration certificate) was
rejected. The current one follows the user's choice: columns left, results centre, chat right
(approved change from the plan's chat-left layout), in the user's colours: charcoal and
steel blue (dark, default), forest green on warm white (light). A landing page (requested by the user, an addition to the plan) is at `/`; the workspace is at
`/app`. Its claims about unbuilt features must stay worded as planned.
Week 1 is complete (the user asked on 6 Dec 2026 to complete it): finish review done, the
design system is in `DESIGN.md`. Start the backend from the repository root:
`uvicorn backend.main:app --reload`.
Week 2 (approved 6 Dec 2026) is built: upload, rule-based schema detection, SQLite registry and
preview. Uploads are kept in `.prism/` (user's choice, instead of a session temp folder); Excel
files with several sheets are rejected. `/app` starts completely empty (user's choice, 6 Dec 2026); the
example data in `frontend/src/example.ts` appears only on the landing page. (A looping example in the empty `/app` was built on 16-17 Dec 2026 and removed again the same day at the user's request: do not bring it back unless asked.)
Phase 1 (Weeks 1-5) is built (approved 6 Dec 2026). Decisions are in `docs/phase1-decisions.md`.
User choices: queries run on Prism's own typed reading of the file; the citation says GROUP BY
only when the query has one; the backend refuses other websites and unknown host names.
Questions on one SQLite table (an addition to Phase 1, approved 6 Dec 2026): read live and
read-only, binary columns left out, no size limit beyond the time limit (user's choices).
Phase 2 Week 6 (approved 6 Dec 2026) is built: `describe_dataset` and `detect_outliers`, each
checked by an independent verifier; not yet reachable from the chat or screen (Week 7 on). The
user agreed the interface (`orchestration/tools/eda_tools.py`) and chose: IQR unless code rules
pick Z-score, never a model; numpy computes and pandas and scipy verify; the Week 9
`ValidationResult` is used from now. Push only when the user says so; ask first. Phase 3 and later are
not approved. Define each tool's interface before computing.
The user approved the rest of Phase 2 (Weeks 7-9, "complete phase 2", 6 Dec 2026). Week 7 is
built: correlation, distribution and categorical tools, all analysis tools reachable from the
chat. User choices: SQL answers keep a structural check and say so; normality tests come from
scipy alone and are labelled as not cross-checked; one correlation method per matrix; the code
block is a Python snippet.
Week 8 is built: charts chosen by rule, each checked against the data, drawn with Plotly
(its send-to-cloud button switched off).

Week 9 is built (full EDA report, per-section checks, one-file HTML download): Phase 2 is complete
pending Linux and browser checks. Decisions: `docs/phase2-decisions.md`. Not pushed; ask first.
Phase 3 was approved later (see below).
Added at the user's request (6 Dec 2026): "why did you use that method?" is answered by rule from the
previous answer's citation, with no model call (`orchestration/response/why.py`).
Fewer model calls (user said "do the best practice", 6 Dec 2026, after an Opus plan): strict-pattern
routing skips Tier 2, findings for the analysis tools and single-value SQL are written by rule,
plans and findings are cached in memory, Groq gets low reasoning effort, 20 rows go to the model.
Details: `docs/phase2-decisions.md`. The model remains the fallback for everything else.
Chats are kept by the backend in `.prism/prism.db` (user's request, 6 Dec 2026; local only, no
accounts), with search; the browser no longer stores them. Going online later is a separate phase
that needs the user's approval (it changes the "data stays local" rule).

Phase 3 approved 6 Dec 2026, built one week at a time (decisions: `docs/phase3-decisions.md`). Week 10 (cleaning) is
built: detect/propose/apply, versions as `_v2` Parquet datasets, approval checklist. Week 11 (encode, scale, features)
is built the same way (user's choices in `docs/phase3-decisions.md`); data-preparation tools are offered to the model only for
preparation questions. Weeks 12-16 are built, so Phase 3 is complete pending the user's manual test (6 Dec 2026): hypothesis tests, regression, model comparison, importance and SHAP, integration test. Phase 4 is not approved. The landing preview is a looping scripted example (`frontend/src/demo.ts`).
A question Prism cannot read gets a "Did you mean ...?" button when it is close to a question it understands (`orchestration/suggest.py`, rule-based, user's request 6 Dec 2026).
Plan v2 (`Implementation Plan v2 Restructured Phase Order.pdf`, user's instruction 6 Dec 2026) now governs: Phase 4 = Weeks 17-23 (MLflow, live data, Kafka), Phase 5 = Weeks 24-27 (the old polish phase, reports, demos, video). User approved all of Phase 4 ("go all in", 6 Dec 2026) and chose: Spark and Kafka run in Docker (`docker-compose.yml`, `streaming/`), packages `confluent-kafka` and `deltalake` added, and outgoing GET polling of a user-nominated URL (the one exception to "data stays local", with limits in `docs/phase4-decisions.md`). Weeks 17-23 are built: MLflow logging to `.prism/mlflow` (SQLite), run comparison, folder watcher, API poller, Kafka producer, Spark consumer to Delta, live stream panel; decisions in `docs/phase4-decisions.md`. The Kafka and Spark containers are stopped when idle; `pytest -m integration` runs the end-to-end stream test. Phase 5 (Weeks 24-27) is not approved. Not pushed; ask first.
Clustering (`cluster_data`, the Weeks 14-15 gap) is built (user approved 7 Dec 2026: k-means with silhouette; decisions in
`docs/phase3-decisions.md`). Classifiers already existed (`compare_models`, `train_classifier`: logistic regression, random
forest, XGBoost on yes/no and category targets); the landing page and roadmap now say so. All local commits were pushed on 7 Dec 2026 at the user's request.
Phase 5 is approved one week at a time (decisions: `docs/phase5-decisions.md`). Week 24 (approved 7 Dec 2026) is built: a
one-file HTML report for any answer, and "Open this answer" in the Runs panel. Week 25 (approved 7 Dec 2026) is done: the three demo flows ran, the script is `docs/demo-script.md`, model tools get
180 s and flow 1 uses `data/demo_orders.csv`. Week 26 (approved 7 Dec 2026) is written: README, `docs/architecture.md`, a post
draft; the `v1.0.0` tag needs the user's yes. Week 27 (approved 7 Dec 2026) is built: a video and a
narration script in `brag-output/` (not committed); the user records the voice. The user rejected two
short cuts; the current one is an 11-minute walkthrough (`brag-output/work/walkthrough.mjs`). The user supplied an ElevenLabs voiceover; the final is
`brag-output/prism-final.mp4` (8.6 minutes), awaiting their viewing.
Landing roadmap panel shows a winding glowing road, phase 1 to 4, when nothing is pointed at.
Plan v3 (8 Dec 2026) order: its four "Immediate Actions", then near-miss and validation fixes,
multi-file and Excel sheets, forecasting and time series tests, PostgreSQL questions. The user
approved the immediate actions on 8 Dec 2026 (freeze: `docs/backend-freeze.md`), then Priority 1,
including a forecast refusal (since removed). On 8 Dec 2026 the user asked to complete all the
priorities, then test fully, then push if everything passes. Priorities 1-4 are built (as built:
`docs/v3-amendments.md`); the user's manual test and the push are pending. The video predates them.
Forecasting uses Holt-Winters and ARIMA, not Prophet (it fails on Windows; user's choice).
Database tests need `PRISM_TEST_PG_DSN` (`docker compose --profile pg up -d postgres`).
The repository stays private (see `docs/phase5-decisions.md`).

Plan v4 (`Implementation Plan v3 Scale and Delivery.pdf`, user's instruction 9 Dec 2026; called v4 here because its own
text says "v4" and "Plan v3" above means the Extended Features plan) now governs the remaining work: Stage 0 release, Stage 1
engine interface and memory-aware ML, Stage 2 Spark backend, Stage 3 speed and benchmarks, Stage 4 packaging, Stage 5 refresh.
Approve one stage at a time. Stage 4's hosted app would hold other people's data (breaks "data stays local"): ask first; the user
said on 9 Dec 2026 it is future work. Stage 0 approved 9 Dec 2026: refusal heading reworded ("Outside what this data can show"
for deliberate refusals), history scanned for secrets (clean), `v1.0.0` tag (already existed, on d1e384c; the user chose to keep it and tag main as `v1.0.1`).
Stage 1 (approved 9 Dec 2026) is built: the engine interface (`backend/engines/`) and memory-aware ML (stratified
sampling by DuckDB when the memory estimate is over `PRISM_ML_MEMORY_SHARE` of free memory, learning curves, most
recent rows for forecasts); decisions in `docs/v4-amendments.md`. Stage 2 (approved 9 Dec 2026, "complete stage 2") is built: Spark execution backend. Local Spark (PySpark 4.0.0, JDK 17 installed by the user) runs SQL and classifiers on Parquet files, chosen when the user ticks "Run on Spark" or when a Parquet file would not fit in memory; every answer says which engine ran and why; queries are never translated (`backend/engines/sql_subset.py` refuses what could differ); Parquet files too big to upload are registered by path. The Docker `spark` profile adds a cluster (Spark Connect, SQL only) reading an S3-compatible store; the user chose SeaweedFS because MinIO images are gone. Decisions: `docs/v4-amendments.md`. The `v1.1.0` tag is deferred until the user says. The 15 GB manual run is done (8 cores: 102 s; settings `PRISM_SPARK_CORES`, `PRISM_SPARK_SECONDS`). Also built beside it (user's requests, 9-10 Dec 2026; notes in `docs/v4-amendments.md`): plain-English rewording of answers (Phi-4, numbers checked), rule-written "What this means" notes and an optional summary in the report, "generate a report" routing, and model findings whose numbers are checked against the result (share and gap figures worked out in code). Stage 3 (approved 10 Dec 2026) is built: a security fix to on-disk SQL, `benchmarks/` (speed baseline, 92 known-answer questions replayed in their own CI job, a local slowdown guard), a result cache for every tool and idle shutdown of local Spark; results and the speed items not built are in `docs/v4-amendments.md`. `v1.3.0` is tagged and pushed (16 Dec 2026, CI green). Stages 4-5 (packaging, refresh) are on hold: on 16 Dec 2026 the user
switched to Prism Studio. Proposals for real-cluster support and an enterprise-ready version are in `docs/future-work.md` (not approved).

Prism Studio (`Implementation Plan Prism Studio.pdf`, 16 Dec 2026): 15 weeks, `v1.5.0` core (Weeks 1-6), `v1.6.0` Spark (7), `v1.7.0` Power BI
export (8-9), `v1.8.0` Studio v2 (10-15). Approve one week at a time. The plan's "Studio add-on plan" is not in the repository.
Week 1 (the prototype gate, approved 16 Dec 2026) is built and its five gate tests pass on both benchmark datasets: `backend/studio/`,
`/api/studio`, a bare `/studio` page, `benchmarks/studio_data.py`, `tests/studio/`. Decisions and differences from the plan: `docs/studio-decisions.md`.
The user approved building Weeks 2-8 together (16 Dec 2026); Weeks 9-15 are not approved. Studio testing rule (user's choice, 16 Dec 2026,
replacing an earlier "once a week"): do not run the full suite while building Studio. Run `tests/studio/` and the existing tests next to what was
touched, and run the full suite once at the end of Week 8 (the user confirmed this, 16 Dec 2026, when I asked about "week 9").
Week 6 (HTML export: aggregated or include-data, an "Advanced analytics" button, 1 GB timings in `benchmarks/studio_timings.json`) is built, not yet committed when this was written; `v1.5.0` needs the user's yes and the missing add-on plan.
Week 7 (Studio on Spark: one SQL text for both engines, engine menu, whole-dashboard refusal, Failed tile with Retry or Switch to DuckDB; decisions in `docs/studio-decisions.md`) is built; the S3 cluster path was not run (Docker off). Phi-4 cannot serve Studio edits (its Azure deployment rejects tool calls, retested 16 Dec 2026). `v1.6.0` needs the user's yes.
Week 8 (Power BI export: `backend/studio/powerbi/` dax_map, tmdl, pbir, package; Microsoft's schemas pinned in `schemas/`; Desktop 2.161.732.0; `jsonschema` added) is built; the plan's "relative path" for the Parquet file is replaced by a `DataFolder` parameter (needs the user's yes). Week 9 (approved 16 Dec 2026) is built: the export was opened in Desktop 2.161.732.0 and every tile compared with Studio's through
`python -m tests.studio.powerbi.compare` (212 comparisons, 0 mismatches, 6 known differences; `tests/studio/powerbi_results.md`). Power BI merges text that differs only by capitals,
so such an export is blocked. Weeks 10-15 are not approved; `v1.5.0`, `v1.6.0`, `v1.7.0` and the push need the user's yes.
CI runs the full suite on push. Weeks 2 (973 passed) and 1 (915) were each checked in full before their commits. Weeks 3 (filters, cross-filtering, layout),
5 (plain-English edits: patches, rules, one model tool `propose_patch`, ambiguity questions, 46 known requests) and 4 (checks with a pandas recount, query planner, run limits and cancel, history and undo, edit lock, dataset events, field remapping) are built and
committed without the full suite; `tests/studio/` passes.
On 16-17 Dec 2026 Studio UI changes were made at the user's request: the date range is a drop-down calendar with Apply and
Clear, the category filter a searchable drop-down with Apply, tile titles follow the grain, "How this is calculated" opens as a
panel, an opening screen in which a canvas double helix gathers into the home-screen pyramid, which flies to the header logo,
and a fix for a blank page when a tile changed type. The out-of-scope decision of 17 Dec 2026 (Power BI's cloud connectors,
MCP model editing, comments and Office embedding) is in `docs/future-work.md`. Full suite on 17 Dec 2026 (at 59976a7): 1193
passed, 5 skipped (3 PostgreSQL without `PRISM_TEST_PG_DSN`, 2 others), 3 deselected, 0 failed; frontend tsc, eslint and vitest
(55 tests) clean. The user's click-through guide is `docs/studio-manual-testing.md`.
Studio Weeks 10-15 (calculations, 19 more chart kinds, pages and drill-through, linked tables; spec versions 2 and 3) were approved
on 17-18 Dec 2026 ("complete the further task upto week 15") and are built, each week reviewed by an Opus tester and merged on `main`
(decisions: `docs/studio-week10.md` to `-week15.md`, reviews `docs/studio-review-*.md`, summary in `docs/studio-decisions.md`). Full suite on
18 Dec 2026: 1769 passed, 7 skipped, 0 failed; Power BI Desktop 2.161.851.0: 538 comparisons, 0 mismatches. Nothing is pushed after `v1.3.0` and
no tag exists for `v1.5.0` to `v1.8.0`: both need the user's yes, as do the many "needs the user's yes" items in those files. The Studio plan has no
week after 15. Browser click-through of the new features, the Docker Spark/S3 path and slicers in Desktop are not verified.

Run tests: `.venv/Scripts/python -m pytest -rxXs`

Provisional until designed: the session and message
payloads in the acceptance test (Week 4). Responses have four sections, including validation.
