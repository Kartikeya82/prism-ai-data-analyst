# Prism: an AI data analyst whose answers you can check

[![CI](https://github.com/Kartikeya82/prism-ai-data-analyst/actions/workflows/ci.yml/badge.svg)](https://github.com/Kartikeya82/prism-ai-data-analyst/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB) ![React](https://img.shields.io/badge/React-TypeScript-61DAFB)
![FastAPI](https://img.shields.io/badge/FastAPI-DuckDB-009688) ![LangGraph](https://img.shields.io/badge/LangGraph-orchestration-444)

Load a file, ask a question in plain English, and get an answer that shows its work: the finding,
the method and why it was chosen, the code, and whether a second implementation got the same
figures. The model does not write analysis code. It picks from a fixed catalogue of tools, and
statistical methods are chosen by rules.

![A model explained, with feature importance and SHAP charts](docs/images/explain.png)

## What it does

- **Ask in SQL terms:** totals, filters and rankings. The model writes one read-only `SELECT`,
  which is checked before it runs. Simple sums, averages and counts are recounted with pandas; other
  queries are marked "Not recounted".
- **Explore:** a full EDA report, correlations, distributions, outliers, charts.
- **Prepare:** cleaning, encoding and new features, applied only after you approve each step.
- **Model:** hypothesis tests, regression, classifiers and regressors compared by
  cross-validation, SHAP explanations, k-means clustering.
  A file too large for the memory allowed is trained on a stratified sample drawn by DuckDB, with a
  learning curve (never called "sufficient") and the sample's size and class counts shown.
- **Look ahead:** forecasts with a 95% range (Holt-Winters or ARIMA, chosen by rule and tested on
  held-back data), and tests for stationarity, autocorrelation and trend.
- **Databases:** questions on a SQLite table, or on a random 500-row sample of a PostgreSQL table.
- **Combine:** each sheet of a workbook is a table; tables are joined or stacked after you see what
  would happen and approve it.
- **Future work:** real-cluster support and an enterprise-ready version are proposed in `docs/future-work.md`.
- **Plain English:** ask "explain this simply" and the answer is reworded without new numbers (every figure is checked against the original). Reports carry a "What this means" note per section and an optional summary. Share and difference questions get their totals, shares and gaps worked out in code, and the model's wording is rejected if it states a number that is not in the result.
- **Big files:** tick "Run on Spark" to answer SQL questions and train classifiers on a Parquet file with Spark, A Parquet file that would not fit in memory is queried by DuckDB straight from disk, and Spark trains its classifiers. Every answer says which engine ran and why, and queries Spark could answer differently from DuckDB are refused rather than translated. Parquet files too large to upload can be registered by path (`POST /datasets/register`). Needs `pip install -r requirements-spark.txt` and a 64-bit Java 17; an optional Docker cluster (`docker compose --profile spark up -d --build`) answers SQL from an S3-compatible store.
- **Live data:** watched folders, API polling, and a Kafka to Spark to Delta stream.
- **Keep the record:** every answer is an MLflow run and downloads as one offline HTML file.
- **Say no:** cause and what-if questions are refused, and an answer that leaves out a
  column you named carries a warning.

![A full exploratory report with each section checked](docs/images/eda.png)

## Measured

**Answers** (10 Dec 2026, `openai/gpt-oss-120b` on Groq): on 92 questions with known answers, Prism
reached the right tool for 92 and gave the right answer for 91. The miss was the model filling a
test's arguments wrongly; Prism reported that it could not run it.

Read that with its limits: the questions were written for this project, about its own demo file
(5,000 rows). 6 are questions Prism must refuse, 52 reach the model and the rest are answered by rules.
Expected figures are worked out again from the CSV with pandas and scipy; for model accuracy,
forecasts and clusters the check is a weaker stated rule. It is a guard against regressions more
than a measure of accuracy on your data. CI replays it on every push
([benchmarks/](benchmarks/)).

**Speed** (seconds; one Windows computer, 20 cores, 15.7 GB RAM, Spark with 8 cores and 6 GB;
Parquet files; the model's time not included):

| Operation | 10 MB, 2.3 million rows | 1 GB, 230 million | 15 GB, 3.5 billion |
|---|---|---|---|
| SQL group-by, DuckDB | 2.5 | 2.3 | 17.7 |
| SQL group-by, Spark | 0.5 | 5.2 | 75.8 |
| SQL filtered average, DuckDB | 2.3 | 2.3 | 18.2 |
| SQL filtered average, Spark | 0.3 | 2.4 | 34.7 |
| Describe every column, pandas | 4.2 | too big to load | not run |
| Correlation matrix, pandas | 20.2 | too big to load | not run |
| Random forest, pandas | 65 | not run | not run |
| Random forest, Spark | 818 | not run | not run |

Medians of three runs (one run for the 15 GB file and the random forests). Spark also takes 9 to 16 s
to start, once. At 10 MB, DuckDB loads the whole file and recounts the result with pandas; Spark and
the larger files do not. Asking the same thing about an unchanged file again returns the kept result.

## How it is built

```mermaid
flowchart LR
  UI["React workspace"] --> API["FastAPI"]
  API --> G["LangGraph: intent, plan, execute, validate, explain"]
  G -->|"rules first, else a model"| P["Pick one tool"]
  P --> S["Sandboxed process: DuckDB, pandas, scikit-learn"]
  S --> V["Independent verifier"]
  V --> A["Finding, method, code, check"]
  A --> UI
```

- **Interface** (`frontend/`): React, TypeScript, Tailwind, Plotly.
- **Orchestration** (`orchestration/`): the tool catalogue, routing, and the only code that calls a model.
- **Analysis** (`backend/`): data access, sandboxed tools, verifier, charts, reports.

The reasoning behind the design is in [docs/architecture.md](docs/architecture.md).

## Prism Studio (dashboards)

Studio (`/studio`, opened from "Advanced analytics" once a file is open) builds a dashboard from a
file by rule, lets you change it in plain English, and checks every tile: a read-only query, then an
independent pandas recount where the file is small enough (`Verified`; otherwise `Query checked`).
"Export…" writes one HTML file that opens offline. It holds the totals and breakdowns, not your rows,
unless you choose "Include data" (limit `PRISM_STUDIO_EXPORT_MB`, 50). "Download Power BI project" writes a `.pbip` project (a semantic model in TMDL, a one-page report in PBIR,
the rows as Parquet) that opens in Power BI Desktop; a dashboard it cannot reproduce is blocked with the reason (including text that differs only
by capitals, which Power BI would merge). Open the `.pbip`, set the `DataFolder` parameter to the folder holding `data/` when Power BI
asks, and refresh. Checked against Power BI Desktop 2.161.732.0: every tile's numbers match Studio's in the five test dashboards
(`tests/studio/powerbi_results.md`, with the known differences: blank where Studio shows 0 or "Unknown", abbreviated card values).
Studio also does calculations (year over year, running total, rank), pie, area, waterfall, funnel and other
charts, several pages with drill-through, and linked tables (a many-to-one link between two files, with
unmatched rows shown as "Unknown"), on DuckDB and Spark and in the Power BI export (Desktop 2.161.851.0: 538
comparisons, 0 mismatches). Timings on the 1 GB benchmark
file are in `benchmarks/studio_timings.json`. Decisions: [docs/studio-decisions.md](docs/studio-decisions.md).

## Your data

Files stay on your computer and database connections are read-only. When a model is needed it
receives your question, the column names, types, row count and null rates, your last three questions
with the tools or SQL used, and up to 20 result rows. Loading a file sends nothing. Many common
questions are answered by rules, with no model call at all.

## Run it

Needs Python 3.12, Node.js 26, Git and a free [Groq](https://console.groq.com) API key. Docker only
for the stream.

1. `git clone https://github.com/Kartikeya82/prism-ai-data-analyst.git && cd prism-ai-data-analyst`
2. `python -m venv .venv`
3. `source .venv/Scripts/activate` (Linux or macOS: `source .venv/bin/activate`)
4. `pip install -r requirements.txt`
5. `cp .env.example .env`, then put your key in `GROQ_API_KEY`
6. `uvicorn backend.main:app --reload`
7. In a second terminal: `cd frontend && npm ci && npm run dev`
8. Open http://localhost:5173/app and load `data/demo_orders.csv`

Uploads, chats and runs are kept in `.prism/` (ignored by git); delete it to start again.

**Tests:** `pytest -rxXs` (those needing a key are skipped without one), and `pytest -m integration`
for the stream, with Docker. Contributors: `pre-commit install`.

## More

- [Tracking and live data](docs/live-data.md): MLflow, folders, APIs and the Kafka stream
- [Demo script](docs/demo-script.md): the three flows in about five minutes
- `docs/phase*-decisions.md`: what was decided at each stage, and why
