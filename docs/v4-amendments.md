# Plan v4 (Scale and Delivery): decisions and what was built

Source: `Implementation Plan v3 Scale and Delivery.pdf` (9 Dec 2026), called v4 here. Approved one
stage at a time.

## Stage 0 (9 Dec 2026)

- Refusals show "Outside what this data can show"; every other failure still says "Couldn't answer".
  The backend marks a refusal with `declined: true` (causal and what-if questions, and adding up
  rows over time on a PostgreSQL sample).
- History scanned for secrets: clean (only `.env.example`, with empty values, was ever committed).
- `v1.0.0` already existed (on d1e384c, 8 Dec). The user chose to keep it and tag main as `v1.0.1`.

## Stage 1: engine interface (Weeks 1-2)

- `backend/engines/`: `base.py` (the `ExecutionEngine` interface: `profile`, `execute_sql`,
  `transform`, `train_model`, `get_capabilities`), `duckdb_engine.py` (SQL), `pandas_engine.py`
  (every other tool), `strategy.py` (`pick` finds the engine from the capabilities; `run` is what the
  orchestrator calls). The orchestrator no longer calls a tool or imports DuckDB directly.
- Tool code is untouched: an engine calls the registered tool. The join, stack and apply tools stay
  outside the registry and the interface (user's default, 9 Dec 2026): Stage 1 covers the registry.
- `tests/test_engines.py`: every tool has exactly one engine; no engine claims an unregistered tool.

## Stage 1: memory-aware ML (Week 3)

User's choices (9 Dec 2026): direct DuckDB reading is used only to sample for training (SQL keeps
Prism's typed reading); a file that fits is loaded exactly as before; the learning curve's points
are sample sizes with 80% trained per fold; `psutil` (7.2.2) was added to read free memory.

- Budget: `PRISM_ML_MEMORY_SHARE` (default 0.5) of free memory (on Linux and macOS, of at most the
  sandbox limit). Estimate: rows x predictor columns after encoding x 8 bytes x 6 (raw table, design
  matrix, train/test copies, estimator working memory). Both are estimates and are shown as such.
- If the estimate is larger than the budget, DuckDB draws the rows (`backend/analytics/ml/sampling.py`,
  `duckdb_engine.py`): a quota from each class for a target with 2 to 10 values (proportional, but
  every class keeps at least 5 rows), else 20,000 random rows. One thread and a seed of 42, so the
  sample is the same each time. Only the sample reaches pandas; it is typed with the types stored when
  the file was loaded. CSV (UTF-8) and Parquet are read by DuckDB; any other file is loaded as always.
- The 20,000-row training cap stays. Results carry `memory` (loaded as full or sample, estimate and
  budget, rows in the file, sample size, class counts in the file and in the rows trained on).
- Learning curve (`learning_curve.py`): the best model only, when the sample has at least 10,000
  rows. The same 5 folds at 5,000, 10,000 and the whole sample (at most 20,000); the scores are paired
  by fold. The largest size is compared with 10,000: no measurable gain past 10k (95% interval within
  0.005 accuracy, or 1% of RMSE), still improving (interval above zero), else inconclusive. A sample
  is never called sufficient. Checked by `curve_verifier.py`: the arithmetic of every point, the gain,
  its interval and the label are recomputed, and the smallest size is refitted and scored with
  scikit-learn. The other sizes are not refitted (stated in the citation).
- Forecasting: when the date and value columns of a file would not fit, the most recent rows that
  fit are read (the earliest date among them is dropped, as a cut can leave it short) and the answer
  says so.
- Not changed: `run_regression` (no cap) and `cluster_data` (3,000-row cap) are not memory-aware; the
  200 MB upload limit stays, so the "too large" case is tested with a small memory share instead of
  a huge file.

## Stage 2: Spark execution backend (approved 9 Dec 2026)

User's choices: PySpark 4.0.0 with JDK 17 (the user installs Java; Prism installs nothing),
register-by-path for Parquet only (not in the plan), Spark runs `run_sql_query` and, in Week 6,
classifiers.

Week 4 (Spark locally):

- `spark_status.py` finds PySpark and a 64-bit Java 17 without importing PySpark (JAVA_HOME, then
  where winget installs Temurin, then the PATH) and says what to run when one is missing. The
  answer is kept; `GET /engines/spark` reports `missing | off | starting | ready | failed`.
- `strategy.pick(tool, dataset, prefer)` returns a `Choice` (engine, operation, reason, file facts).
  Spark is chosen only when the person ticks "Run on Spark", or when a Parquet file's pandas load
  would exceed the memory budget and Spark is ready. A CSV stays on DuckDB. Asking for Spark when
  it cannot run is refused with the reason. Nothing falls back silently.
- Every response has `engine: {name, reason}` (`duckdb`, `pandas`, `spark-local`); the Method
  section shows "Engine: ... because ...", the SQL citation names the engine, and MLflow logs an
  `engine` param.
- `SparkEngine` (`spark_engine.py`) imports pyspark only when a query reaches it. One local session
  per backend process (`local[2]`, `PRISM_SPARK_MEMORY` heap, default 2g; ANSI mode, UTC), the
  file is the table `data`, results are cut to 1,000 rows, a query is stopped after 60 s. It sets
  `SPARK_HOME` to the pip package's own Spark, because another Spark named by that variable on the
  machine broke the launch. Starting takes about 17 s on first use.
- Still to come: the SQL subset check and equivalence suite (Week 5), larger-than-memory proof and
  register-by-path (Week 5), MLlib classification and the cluster (Week 6).
