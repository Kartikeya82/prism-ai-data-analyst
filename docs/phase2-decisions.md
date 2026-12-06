# Phase 2: decisions

- **Numbers come from numpy; pandas and scipy check them.** Every analysis tool is verified by
  independent code, and the answer says which figures were checked. Tolerance: relative 1e-9.
- **Outliers:** IQR by default. Z-score only when the user's words ask for it (rule-based, never
  the model).
- **Correlation:** one method per matrix. Pearson only if every column passes the normality test,
  otherwise Spearman.
- **Normality tests** come from scipy alone and are labelled "not cross-checked".
- **The model supplies column names only.** It never picks a method or a data source.
- **Charts** are chosen by rule, checked against the data, and drawn with Plotly (its
  send-to-cloud button is off). Figures carry plain lists, and labels are HTML-escaped.
- **Full EDA (Week 9):** `run_full_eda` builds sections (overview, quality, distributions,
  correlations, categories) from the same tools, each with its own check. The report can be
  downloaded as one HTML file that works offline.
- **Code block:** a Python snippet that reproduces the result.

## Fewer model calls (added at the user's request, 6 Dec 2026)

Groq's 200,000 tokens a day run out well before its 1,000 requests a day (about 3-5k tokens a
question), so the work cuts tokens first.

- **Routing:** a question that matches a strict pattern whole ("perform EDA", "outliers in
  revenue", "correlation between A and B", "distribution of X") goes to its tool with no model
  call. Column names must be exact and of the right type. Anything else goes to the model.
- **Written findings:** for the seven analysis tools, and for a single-value SQL result, the
  Finding is written by rule from the checked output (`orchestration/response/findings.py`).
  The model still words every other SQL finding.
- **Plan cache:** the tool and arguments chosen for a question are kept in memory, keyed on the
  question, the schema, the last three turns and the model. Tools always run again, so results
  are never stale.
- **Tokens:** Groq is asked for low reasoning effort (`LLM_REASONING_EFFORT` in `.env`); 20 rows,
  not 50, go to the model; each call logs its tokens to `prism.llm`.
- **Not done:** a whole-answer cache (it would break live SQLite reads) and a meaning-based
  cache (near matches give wrong answers).
