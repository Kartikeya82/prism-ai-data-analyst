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
