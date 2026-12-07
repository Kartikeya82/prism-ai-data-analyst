# Prism: AI Data Analyst

Prism is a browser-based data analyst. You upload local data, ask a question in plain
English, and get a validated result with an explanation of the method used. The AI chooses
from a fixed catalogue of tools instead of generating code, and statistical methods are
selected by explicit rules.

> **Status:** Phases 1 to 4 are built, and from Phase 5 the reports and history (any answer downloads
> as one HTML file). Demos, write-up and film are to come. You can
> load a CSV, Excel (.xlsx), Parquet or JSON file, ask about it in plain English, and get a finding,
> the result table, the method, the code and a validation check. Beyond questions in SQL: a full
> EDA report, data cleaning and encoding with your approval, hypothesis tests, regression, models
> (classifiers for yes/no and category columns, regressors for numbers), clustering, SHAP
> explanations, MLflow run tracking, watched folders, API polling and a live Kafka stream. You can
> also ask about one table of a SQLite database, and browse the tables of a PostgreSQL database
> (both read-only).

## Response format

Every answer contains:

1. **Finding:** the result in plain language, worded by the model
2. **Method citation:** what was run
3. **Code block:** the SQL or the Python behind the result
4. **Validation indicator:** what was checked. Figures from the analysis tools are recomputed by
   an independent verifier; a SQL answer gets a structural check and says that is all it is

## Architecture

| Layer | Technology | Role |
|---|---|---|
| Frontend | React, Vite, TypeScript, Tailwind, react-plotly.js charts | Chat panel and workspace |
| Backend | FastAPI, DuckDB, Pandas, SQLite | Data access and sandboxed query execution |
| Orchestration | LangGraph | Turns a question into one tool call from a fixed catalogue and words the finding |

Models are called only through one provider interface and configured in `.env`: by default
`openai/gpt-oss-120b` on Groq for both tool selection and the finding. Google Gemini and
OpenRouter (free models only) are options.

**What leaves your machine** when you ask a question: the question, the column names, types, row
count and null rates, your last three questions with their SQL, and up to 20 result rows. Loading a
file or browsing a database sends nothing. Questions about a SQLite table send the same things;
the database path, its file name and the table name are not sent. Free provider tiers have low rate limits; when the
finding model is over its limit, the result is still shown without a worded finding.

## Repository layout

| Folder | Contents |
|---|---|
| `frontend/` | React app |
| `backend/` | FastAPI app |
| `orchestration/` | LangGraph agents and tools |
| `tests/` | Pytest suite |
| `docs/` | Architecture notes and write-up |
| `data/` | Demo datasets |
| `scripts/` | Development helpers |

## Roadmap

| Stage | Weeks | Goal | Status |
|---|---|---|---|
| Before writing code | 1-2 days | Interfaces, demo data, test fixtures, CI | Complete |
| 1. Foundation | 1-5 | Upload data, ask a question, get a validated SQL result | Complete |
| 2. EDA engine | 6-9 | Validated exploratory analysis and interactive charts | Complete |
| 3. Cleaning, statistics, ML | 10-16 | From raw data to a trained, explained model | Complete |
| 4. Tracking, live data, streaming | 17-23 | MLflow runs, watched folders, API polling, Kafka and Spark | Complete |
| 5. Polish and final video | 24-27 | Reports, demos, write-up, film | Weeks 24 (reports, history) and 25 (demo flows) done |

The plan is `Implementation Plan v2 Restructured Phase Order.pdf` (it replaced the first plan's
phase order; Phases 1 to 3 are the same). Decisions are in `docs/`.

## Tracking and live data

- **MLflow.** Every answer is recorded as a run in `.prism/mlflow`. View them in Prism (the Runs
  button compares runs) or in MLflow's own page:
  `MLFLOW_DISABLE_TELEMETRY=true DO_NOT_TRACK=1 mlflow ui --backend-store-uri sqlite:///.prism/mlflow/mlflow.db`
  from the repository root (http://localhost:5000). The two variables keep MLflow's own page from
  sending usage data; its built-in Assistant is not used by Prism.
- **Watched folder.** In the workspace, Live sources, name a folder: CSV, Parquet and JSON files
  that land in it are loaded, and column changes are shown.
- **API polling.** Live sources, give a JSON address and an interval. Prism makes a plain GET to
  that one address and keeps the data on this computer.
- **Kafka stream.** Simulated live events flow Kafka, then Spark, then a Delta table that Prism
  reads. Needs Docker Desktop running. From the repository root, in this order (the producer
  creates the topic, and the Spark consumer stops if the topic does not exist yet):

  ```bash
  # 1. Start Kafka and wait until it is healthy.
  docker compose up -d --wait kafka

  # 2. Send a few events. This creates the topic.
  python -m streaming.kafka_producer --kind sensor --rate 0 --count 20

  # 3. Start Spark. It reads the topic in 10-second batches and writes a Delta table.
  docker compose --profile stream up -d consumer

  # 4. Send a steady stream. After 200 events it adds a new field to trigger the drift alert.
  python -m streaming.kafka_producer --kind sensor --rate 5 --count 600 --drift-after 200
  ```

  Then open the workspace and expand **Live stream** in the left column:

  - **Rows, Batches and Latency** grow about every 10 seconds, and the **live** badge shows while
    batches keep arriving (it changes to stopped after a minute with none).
  - **Schema drift** appears once a batch carries a field that the stream did not have before.
  - **Ask about this stream** turns the Delta table into an ordinary dataset, so you can ask
    questions such as "what is the average temperature by sensor?".
  - Each batch is also recorded as a run named "batch N" in MLflow's `prism-stream` experiment.

  Use `--kind transaction` for sales-like events instead of sensor readings. The first start
  pulls images and can take a few minutes. To stop, press Ctrl+C in the producer's terminal,
  then run `docker compose --profile stream down`. The stream data is kept in `.prism/stream`;
  delete that folder to start from nothing. The end-to-end test is `pytest -m integration`.

## Requirements

- Python 3.12
- Node.js 26 LTS
- Git
- An API key for Groq (Google AI Studio and OpenRouter keys are optional)

## Setup

Uploaded files are copied to `.prism/` in the
project folder (ignored by git); delete that folder to reset.

```bash
git clone https://github.com/Kartikeya82/prism-ai-data-analyst.git
cd prism-ai-data-analyst
python -m venv .venv
source .venv/Scripts/activate    # Windows Git Bash; on Linux or macOS: .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env             # then add your API keys
pre-commit install
pytest -rxXs
uvicorn backend.main:app --reload    # http://127.0.0.1:8000/health
```

In a second terminal, start the frontend:

```bash
cd frontend
npm ci
npm run dev                          # http://localhost:5173
```

The landing page is at `/` and the workspace at `/app`. The Vite dev and preview servers
serve both; a static host would need a rule that rewrites `/app` to `index.html`.

Tests that need an API key are skipped without one. Tests for features that are not built
yet are marked as expected failures.

To regenerate the demo dataset: `python scripts/generate_demo_data.py`
