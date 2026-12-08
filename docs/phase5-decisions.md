# Phase 5 decisions

Plan v2 gives Weeks 24-27 no "Done when" checks; the old plan's polish-week checks are used, with
v2's scope added. The user approved Week 24 on 7 Dec 2026; later weeks are asked about one by one.

Choices for the whole phase (user, 7 Dec 2026):
- Reports are HTML only (the browser prints to PDF); no new library.
- The "4 test categories" are correctness, repeatability, response format and end to end.
- Video: a script for the `/brag` skill, and a narration script that the user voices.

## Week 24: reports and analysis history

- Every answer has an `answer_id`, saved with its chat and tagged on its MLflow run. Applying
  cleaning or preparation steps is now recorded as a run too, so the history shows every step.
  "Why did you use that method?" restates an earlier answer and is not a run.
- `GET /chats/report/{answer_id}` renders the saved answer as one offline HTML file: question,
  finding, tables, charts, method, code and validation. A SQL answer says "query check passed", never
  "figures checked". Long tables show their first rows, as on screen, and the file says so. The code
  stays in `backend/reporting/` (v2 names `backend/reports/`).
- The history is the existing Runs panel, not a new sidebar: "Open this answer" reopens the chat at
  that answer. If the chat was deleted, the panel shows what the run itself kept (finding, method,
  validation note), read-only.
- Answers saved before this week have no id, so they have no download button and their runs show the
  kept text only.
- The report button replaces the full EDA's own download button. The earlier
  `/sessions/{id}/report` route is kept.
- Baseline measured on this computer: a full EDA of `data/retail_sales.csv` (50,000 rows) takes
  5.1 s through the API, under the old plan's 10 s.

## Week 25: demo flows (approved 7 Dec 2026)

Script: `docs/demo-script.md`. The user chose both fixes for flow 1:
- On `retail_sales.csv` (50,000 rows) the model comparison took 14 to 35 s alone and passed the
  sandbox's 60 s limit on a busy laptop on battery. The model tools now get 180 s; other tools keep 60.
- That file has no pattern to learn (accuracy no better than guessing), so the demo uses
  `data/demo_orders.csv`: 5,000 rows, where large orders with a big discount are mostly returned
  (`scripts/generate_demo_data.py`). It is made-up data and the script says so.

The four test categories (undefined in the plan; the user agreed these):
- Correctness: the analysis, verifier and chart tests on tables with known answers.
- Repeatability: seeded results come out the same twice (trainer, clustering, demo data).
- Response format: finding, method, code and validation on every answer (`test_response_validator.py`,
  the phase acceptance tests).
- End to end: the phase acceptance tests, `test_demo_flows.py`, and `pytest -m integration` for the
  stream (needs Docker).

Run on 7 Dec 2026, in headless Edge with a temporary store: all three flows passed with no console
errors. Flow 3: 620 rows in 15 micro-batches, the new field `firmware` reported as schema drift, 15
runs in `prism-stream`, and a question on the snapshot answered. `pytest -m integration` passed.

## Week 26: documentation and cleanup (approved 7 Dec 2026)

- `README.md` tells the story with two screenshots (demo data only; no GIF, as v2 says), an
  architecture diagram and eight setup steps. The tracking and live-data detail moved to
  `docs/live-data.md`.
- `docs/architecture.md` answers the plan's five questions. `docs/post-draft.md` is for the user to
  post; nothing is posted by Prism.
- Wording corrected: the model writes no Python, but for totals and filters it does write one
  read-only SQL query. The landing page said it never writes code.
- The `v1.0.0` tag is created only when the user says so.

## Week 27: video (approved 7 Dec 2026)

- The user chose a 60-second `/brag` video, voiced by them, instead of the plan's 3-4 minute screen
  walkthrough with an ElevenLabs voice. No ElevenLabs key or server is used.
- The plan's script is not used. It says only schema and statistics reach the model and that any past
  result can be reproduced exactly; neither is true.
- The user rejected the first cut (zooms over screenshots, no landing page). The second is a real
  recording of the landing page and the workspace on made-up demo data, 67 s long.
- The user found that too fast and asked for time to explain each part. The third cut is a
  walkthrough of about 11 minutes, each part as long as its narration.
- Recording it showed that a chart export sometimes never returns, which stopped all later runs being
  saved. An export now gets 30 s, then the chart is saved as data instead.
- The user supplied an ElevenLabs voiceover of the full script. The walkthrough is cut to it
  (`prism-final.mp4`, 8 min 36 s): still moments give up the time, so movement keeps its speed.
- Out-of-date landing page text was updated before recording ("Early build", phase 5 "Not started").
- Output is in `brag-output/` (ignored by git): `brag.mp4`, `brag.jpg`, `narration-script.md`,
  `share-copy.txt`.

## Repository visibility (8 Dec 2026)

The history was scanned across all 105 commits: no API keys, no `.env`, no local data. It stays
private for now, because every commit carries a personal email address and making a repository
public cannot be fully undone. The plan PDFs, with the author's name, are also tracked.
