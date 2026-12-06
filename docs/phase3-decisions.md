# Phase 3 decisions

Phase 3 (Weeks 10-16) is built one week at a time: each week is built, its "Done when" check is run
and shown, and the next week waits for the user's yes (user's choice, 6 Dec 2026).

Agreed for the whole phase (6 Dec 2026):
- **Cross-validation (Week 14):** stratified 5-fold for classifiers, plain 5-fold for regressors.
  The plan's "5-fold stratified" does not apply to a numeric target.
- **Libraries:** scikit-learn, statsmodels, xgboost and shap are approved; each is added in the
  week that needs it. Week 10 needs none of them.
- **Tools offered to the model:** only those that fit the step, so the tool list does not triple
  its token cost. Not needed yet (10 tools); to be done when Week 11-14 tools arrive.

## Week 10: data cleaning

Tools (`orchestration/tools/cleaning_tools.py`, interface written before the code):
`detect_issues`, `propose_cleaning_plan`, `apply_cleaning_plan`. The first two are routed by fixed
phrases ("clean this dataset", "check the data quality") and offered to the model. The third is
never offered: only the approval button reaches it, with step ids the user ticked; the server keeps
the authoritative steps of each plan.

User's choices:
- Defaults: duplicates, median/most-frequent fills and text-to-number/date conversions are on;
  dropping a column over 50% missing is off until chosen. No claim of "missing at random" is made,
  since Prism cannot test it.
- Versions: Parquet files (`name_v2.parquet`), each a dataset of its own in the registry with a row
  in `versions` (parent, steps, row counts). The chat switches to the new version.
- A SQLite table can be checked but never cleaned: connections stay read-only.
- Model sees `detect_issues` and `propose_cleaning_plan`, in addition to the routing phrases.

Rules (no model involved): a text column is converted when at least 95% of its values parse and none
has a leading zero (007 stays text); dates need a digit and a non-digit. Median for numeric gaps,
most frequent value (first alphabetically on a tie) for text and yes/no. Dates with gaps are
reported, not filled. A converted column is filled in a second "clean" round. Steps run in a fixed
order: drop columns, convert, drop duplicates, fill; values such as the median are recomputed on the
data as it then stands, so a proposal's figure can differ from the applied one.

Checks: counts and fill values are recomputed with pandas; applying replays every step in pandas and
compares row counts, step figures, remaining gaps and the whole table, then reads the written file
back. How many values a conversion cannot read comes from pandas alone and is labelled so. A failed
check writes no version.
