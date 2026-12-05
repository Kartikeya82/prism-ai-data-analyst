# Prism: AI Data Analyst

Prism is a browser-based data analyst. You upload local data, ask a question in plain
English, and get a validated result with an explanation of the method used. The AI chooses
from a fixed catalogue of tools instead of generating code, and statistical methods are
selected by explicit rules.

> **Status:** early build. You can load a CSV, Excel (.xlsx), Parquet or JSON file and see its
> columns and first 100 rows. Asking questions is not built yet; until it is, the workspace shows
> example figures when no file is loaded. Sections marked "planned" describe the target.

## Response format (planned)

Every answer contains:

1. **Finding:** the result in plain language
2. **Method citation:** what was run, and why that method
3. **Code block:** the query or code behind the result
4. **Validation indicator:** whether an independent check agrees

## Architecture (planned)

| Layer | Technology | Role |
|---|---|---|
| Frontend | React, Vite, TypeScript, Tailwind, react-plotly.js | Chat panel and workspace |
| Backend | FastAPI, DuckDB, Pandas, SQLite | Data access, analytics, sandboxed execution |
| Orchestration | LangGraph | Interprets instructions, selects tools, explains results |

Models are called only through one provider interface and configured in `.env`: Groq for
tool selection and Google Gemini for explanations by default, with OpenRouter as an option. Data files stay on your machine; the
dataset schema is sent to the model providers.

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
| 1. Foundation | 1-5 | Upload data, ask a question, get a validated SQL result | Weeks 1-2 built |
| 2. EDA engine | 6-9 | Validated exploratory analysis and interactive charts | Not started |
| 3. Cleaning, statistics, ML | 10-16 | From raw data to a trained, explained model | Not started |
| 4. Polish | 17-19 | Reports, demos, technical write-up | Not started |

The full week-by-week plan is in `Implementation Plan AI Data Analyst.pdf`.

## Requirements

- Python 3.12
- Node.js 26 LTS
- Git
- API keys for Groq and Google AI Studio (or OpenRouter)

## Setup

File loading works; questions are not built yet. Uploaded files are copied to `.prism/` in the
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
