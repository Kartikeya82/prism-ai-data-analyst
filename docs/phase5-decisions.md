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
