# Prism: AI Data Analyst

Prism is a browser-based data analyst. You upload local data, ask a question in plain
English, and get a validated result with an explanation of the method used. The AI chooses
from a fixed catalogue of tools instead of generating code, and statistical methods are
selected by explicit rules.

> **Status:** project setup. The application is not built yet; everything below marked
> "planned" describes the target.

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
tool selection and Google Gemini for explanations. Data files stay on your machine; the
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
| Before writing code | 1-2 days | Interfaces, demo data, test fixtures, CI | In progress |
| 1. Foundation | 1-5 | Upload data, ask a question, get a validated SQL result | Not started |
| 2. EDA engine | 6-9 | Validated exploratory analysis and interactive charts | Not started |
| 3. Cleaning, statistics, ML | 10-16 | From raw data to a trained, explained model | Not started |
| 4. Polish | 17-19 | Reports, demos, technical write-up | Not started |

The full week-by-week plan is in `Implementation Plan AI Data Analyst.pdf`.

## Requirements

- Python 3.12
- Node.js 22 LTS or later
- Git
- API keys for Groq and Google AI Studio

## Setup

There is nothing to install or run yet. Instructions for the backend and frontend will be
added in Week 1.

```bash
git clone <repository-url>
```
