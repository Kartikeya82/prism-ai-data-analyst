# Amendments to Implementation Plan v3

Agreed by the user on 8 Dec 2026. Where this file and the v3 PDF differ, this file wins.

## Priority 1: trust fixes

**SQL recount (replaces gap 1).** Recount only simple SUM, AVG and COUNT queries with Pandas. Label
every other query "not recounted". A recount cannot tell that a query asks the wrong thing; it checks
the figures only.
Done when: a manually tampered result raises a warning.

**Normality and clusters (gap 2).** Run the same test through two independent implementations (for
example two routes through scipy) and compare the statistic, not just pass or fail. Two different
tests are not compared, since they can rightly disagree.

**Query echo (replaces gap 3).** No model call. By rule, read the columns in the generated query and
warn when a column the user named is not in it.
Done when: asking about revenue and getting quantity shows the warning.

**Causal and what-if refusal (added).** By rule, before any model call, refuse questions such as
"why did", "what caused" and "what if" with a fixed message. "Why did you use that method?" is still
answered.

### As built (8 Dec 2026)

- A recount that differs sets validation to "fail" with the label "Recount did not match", and the
  summary is withheld, as for the analysis tools.
- A query that is not recounted keeps validation "pass", labelled "Not recounted", with no tick.
- Recounted: SUM, AVG, COUNT and COUNT DISTINCT of plain columns, with GROUP BY, LIMIT and a WHERE
  made of simple comparisons joined by AND. Date filters, date grouping, OR, LIKE, HAVING,
  arithmetic, joins and subqueries are not.
- Normality tests are derived again from the published formulas (Royston, D'Agostino-Pearson)
  rather than a second route through scipy.
- The column warning applies to model-planned answers only, and ignores everyday names such as
  date, id or total.
- The refusals are word patterns: another wording can get past them.

## Priority 4: PostgreSQL

The sample is random, not the first rows:
`load_from_postgres(connection_string, table, sample_rows=500, strategy="random")`.

## Priority 3: forecasting

The method table leaves some data shapes uncovered and does not test accuracy. To be settled when
that work starts, not now.

## Code locations

The PDF names `orchestration/nodes/validate.py` and `backend/data/reader.py`, which do not exist.
The validate step is in `orchestration/graph.py`; file reading is in `backend/data/schema.py` and
`backend/data/ingest.py`.

## Build decisions for Priorities 2-4 (8 Dec 2026)

Chosen by the user: try Prophet first, with Holt-Winters for seasons if it does not work; add up
repeated dates per period; save the PostgreSQL sample on this computer (table and database name
only) and use psycopg 3; a PostgreSQL service in Docker and on GitHub for testing.

## Priority 2 as built

- A workbook with several sheets becomes one table per sheet; empty or unreadable sheets are named
  with the reason.
- Join and stack start from an open table ("Combine with another table"), show what would happen,
  and run only when approved. The result is a new table that the chat then uses. The tools are
  never offered to the model.
- Join keys are columns of the same name (capitals ignored) and type. Rows with an empty key match
  nothing. A join that would give more than 5 million rows, or 10 times the larger table, is refused.
- `stack_files` takes dataset ids, not paths: the browser never names files on the server.
- The checks are in `backend/analytics/validation/combine_verifier.py`.

## Priority 3 as built

- **No Prophet.** It installs but does not run on Windows: `C:\Windows\System32\tbb.dll` is
  loaded instead of its own (error 0xC0000139). The user chose Holt-Winters over patching it.
- Method, by rule: fewer than 8 periods is refused; a strong season (STL strength 0.6 or more, and
  one season correlating over 0.6 with the one before, after a straight-line trend is removed)
  gives seasonal Holt-Winters, from two full seasons; otherwise under 50 periods
  gives Holt-Winters with a damped trend; otherwise ARIMA with orders up to 2 chosen by AIC, with
  one difference unless the ADF test finds the series stationary. The second season condition was
  added because strength alone called pure noise seasonal.
- With a season, the starting values are set from the first seasons (statsmodels "heuristic");
  estimating them all forecast twice the true level on the demo files.
- With exactly two seasons nothing can be held back, and the answer says it was not tested.
- Every forecast is tried on held-back periods against repeating earlier values, and says so when it
  does no better. It looks at most half as far ahead as the data is long.
- Rows with repeated dates are added up (averaged if the question says "average") per month, week or
  day, and partly covered first or last periods are left out. Gaps are never filled: the question
  is answered with what is missing.
- The ADF test uses at most one lag per eight points, and says it is weak under 50 points.
- "The next 2 weeks" (or days) looks at the data by that period rather than by month.
- One series over all rows: "forecast revenue by region" is declined with the reason. Time series
  questions are routed by rule, without a model call.
- Not cross-checked, and labelled so: the fitted settings, the 95% ranges, and the ADF lag choice
  and p-value table.
- Effect sizes shown: ADF persistence, Ljung-Box lag-1 correlation, Kendall's tau and Sen's slope.

## Wide tables

A model-planned answer about a table too wide to send whole now says how many columns the model saw
(the mitigation listed under the plan's known limitations).

## Priority 4 as built

- "Ask about a sample" on a PostgreSQL table saves a random sample of 500 rows (all rows when there
  are no more) as a dataset, with psycopg 3, read-only and with a 30-second limit. The connection
  string is never saved. Tables over 100,000 rows are sampled with `TABLESAMPLE`.
- Every answer says it comes from a sample and that totals and counts are not the table's.
- Forecasts and time series tests that would add up rows over time are declined on a partial sample,
  since the totals would be a fraction of the real ones. Averages are allowed.
- To try it: `docker compose --profile pg up -d postgres`, then connect to
  `postgresql://postgres@127.0.0.1:5433/shop`. GitHub runs the same tests against its own server.
