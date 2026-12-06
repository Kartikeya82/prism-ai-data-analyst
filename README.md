# Prism: AI Data Analyst

Prism is a browser-based data analyst. You upload local data, ask a question in plain
English, and get a validated result with an explanation of the method used. The AI chooses
from a fixed catalogue of tools instead of generating code, and statistical methods are
selected by explicit rules.

> **Status:** Phase 1 is built. You can load a CSV, Excel (.xlsx), Parquet or JSON file, ask
> about it in plain English, and get a finding, the result table, the method, the SQL and a basic
> check. You can also ask about one table of a SQLite database, and browse the tables of a
> PostgreSQL database (both read-only). Analysis, cleaning, statistics and models are not built
> yet.

## Response format

Every answer contains:

1. **Finding:** the result in plain language, worded by the model
2. **Method citation:** what was run
3. **Code block:** the SQL behind the result
4. **Validation indicator:** what was checked. In Phase 1, that one read-only query ran and
   returned rows; an independent recount of the figures is planned for Phase 2

## Architecture

| Layer | Technology | Role |
|---|---|---|
| Frontend | React, Vite, TypeScript, Tailwind (charts with react-plotly.js are planned) | Chat panel and workspace |
| Backend | FastAPI, DuckDB, Pandas, SQLite | Data access and sandboxed query execution |
| Orchestration | LangGraph | Turns a question into one query and words the finding |

Models are called only through one provider interface and configured in `.env`: by default
`openai/gpt-oss-120b` on Groq for both tool selection and the finding. Google Gemini and
OpenRouter (free models only) are options.

**What leaves your machine** when you ask a question: the question, the column names, types, row
count and null rates, your last three questions with their SQL, and up to 50 result rows. Loading a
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
| 2. EDA engine | 6-9 | Validated exploratory analysis and interactive charts | Not started |
| 3. Cleaning, statistics, ML | 10-16 | From raw data to a trained, explained model | Not started |
| 4. Polish | 17-19 | Reports, demos, technical write-up | Not started |

The full week-by-week plan is in `Implementation Plan AI Data Analyst.pdf`.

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
