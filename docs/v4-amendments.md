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

Week 5 (Spark on data larger than memory):

- `sql_subset.py` decides which queries Spark may run. DuckDB parses the query
  (`json_serialize_sql`); Spark runs only one SELECT on `data` (self-joins allowed) with WHERE, GROUP
  BY, HAVING, ORDER BY, LIMIT, DISTINCT, CASE, CAST, comparisons, AND/OR/NOT, IS NULL, BETWEEN, IN,
  LIKE, arithmetic, `||`, and count, sum, avg, min, max, abs, round, lower, upper, coalesce, length,
  row_number, rank, dense_rank, lag, lead. Anything else (WITH, UNION, subqueries, TRY_CAST, other
  functions, OFFSET, QUALIFY) is refused with the first unsupported feature named. No query is
  translated, and a refused query is never silently run on the other engine.
- Null ordering: DuckDB and Spark sort nulls differently for ascending order (descending agrees). An
  ascending ORDER BY needs NULLS FIRST or NULLS LAST when the column may hold nulls; Parquet
  statistics say which columns do (a column without statistics counts as nullable).
- `tests/test_spark_equivalence.py`: 28 queries give the same answer on Spark and DuckDB (same columns
  and row count, rows in order when the query orders them, numbers to 1e-9 relative, null = null), and
  10 queries are refused. Spark and DuckDB can differ on a float NaN (not null) in a Parquet file; real
  nulls agree, and that is what the fixtures use.
- `POST /datasets/register` registers a Parquet file where it is: the schema (types, row count, null
  counts) comes from the file footer, nothing is copied or loaded. Parquet only, absolute path to a
  `.parquet` file. `scripts/make_big_parquet.py` writes a large file of made-up orders.
- Proof (`tests/test_spark_large.py`): a 303 MB Parquet file (70 million rows, over 2 GB as a table)
  registered by path in under 5 s, then a GROUP BY answered by Spark with a 512 MB heap in 12 s
  including session start, equal to DuckDB's figures on the same file.
- A file over the memory budget is sent to Spark for SQL questions when Spark is ready. When it is not,
  the question stays on DuckDB, which loads the file as before. Other tools still load the whole file
  as pandas (only model training samples), so a registered file larger than memory is for SQL
  questions. A manual run over 15 GB is done (see the end of this file).

Week 6 (classification on Spark, and the cluster):

- `spark_classifier.py`: `train_classifier` can run on MLlib (logistic regression, random forest; no
  XGBoost). Columns are chosen by the same rules as the pandas path, on a 20,000-row sample. 5-fold
  stratified cross-validation, a stratified 80/20 held-out split, accuracy, confusion matrix,
  per-class figures and macro one-vs-rest ROC AUC. The result has the pandas path's shape, so the
  answer reads the same; predictors are the original columns, there is no row cap and no learning
  curve. `spark_verifier.py` redoes the arithmetic with numpy and fits scikit-learn on the sample
  with its own split: the two held-out accuracies must agree within 0.03 (a sanity check, not a
  replay: different engine, smaller table). Spark is used for classifiers only when asked for or when
  the file is over the memory budget. A 4,000-row test takes about 35 s, mostly session start.
- The cluster (`docker compose --profile spark up -d --build`, about 4 GB): an S3-compatible store,
  a Spark master, one worker (2 cores, 1 GB) and Spark Connect on 127.0.0.1:15002. **MinIO was
  replaced by SeaweedFS** (the user chose this on 9 Dec 2026): MinIO's images are no longer
  downloadable from Docker Hub or quay.io. The image is pinned by digest. Keys are `S3_ACCESS_KEY` and
  `S3_SECRET_KEY` in `.env` (never printed); `PRISM_SPARK_REMOTE=sc://localhost:15002` switches the
  Spark engine to the cluster, and answers say `spark-cluster`. Hadoop S3A and the AWS SDK jars are
  added in `spark/Dockerfile`.
- `scripts/upload_to_s3.py` uploads a Parquet file; `POST /datasets/register` accepts the returned
  `s3://prism/<name>.parquet` address (only the footer is read; a small pointer file stands for the
  object so the dataset is listed like any other). A file in the store is read only by the cluster:
  other tools refuse it with a reason, and a local file is refused by the cluster, which cannot see
  this computer.
- **Limit found:** MLlib does not run through Spark Connect (the server rejected the pipeline), so the
  cluster runs SQL only; classifiers run on local Spark. Stated in the code and here.
- `tests/integration/test_spark_cluster.py` (`pytest -m integration`): uploads a file, registers it,
  and a GROUP BY on the cluster equals pandas. The containers are stopped when idle.

Plain English, report notes and checked findings (user's requests, 9-10 Dec 2026; built beside Stage 2):

- **Plain-English rewording** (`orchestration/response/plain.py`). When the question has a plain-English
  word (plain, simple, simply, easy, layman, non-technical, eli5, jargon, "in other words"; "explain" is
  left out on purpose, it also means "explain this model"), the Tier 3 model (Phi-4 on Azure) only
  rewords the finding. Every number in the reworded text must appear in the original, apart from 0, 1,
  -1 and 100; otherwise the rule-written sentence stays. It checks numbers, not tone. A follow-up such
  as "explain this simply" rewords the previous answer without a new query (`plain.follow_up`).
- **Report notes.** Each report section has a rule-written "What this means" paragraph
  (`orchestration/response/meanings.py`: quality, describe, outliers, correlation, distributions,
  categorical). It states what the numbers show and never causes or advice. An optional summary
  (`POST /sessions/{id}/report/summary`, button in the report) has the model reword the notes under the
  same number check; the report works without it. One section's note is written per tool, by hand.
- **Report routing.** "Generate / make / create / build / write / give me / show me a report on this
  data" runs the full EDA report. "Report on revenue" still goes to the model.
- **Checked model findings** (`derived_figures`, `numbers_supported` in
  `orchestration/response/findings.py`; used by `graph._finding`). For a complete result of at most 20
  rows with a label column and a number column, code works out the total, each group's share and the
  gap between the first two groups, and sends them as `derived`; the model never does arithmetic. Every
  number in its wording must be in the result, round to it, or be one of those figures, the question
  or a row count; a misplaced thousands comma ("182,3811") fails. A failed finding is asked for once
  more, then replaced by "The result has N rows; see the table. The model could not write a summary
  (...)". Tests: `tests/test_finding_numbers.py`. Not checked: whether the words are true beyond the
  numbers.

15 GB run (10 Dec 2026, local Spark): `scripts/make_big_parquet.py` now makes chunks on several cores
(about 230 million rows per GB; 15.2 GB, 3.5 billion rows, written in 23 minutes). Registered by path in
under a second. The same GROUP BY gave identical counts and `qty` sums on Spark and DuckDB (averages
within 2e-11). With 2 cores and the default 60 s limit Spark was stopped at 20 of 119 tasks (about
10 minutes were needed). New settings `PRISM_SPARK_CORES` (default 2), `PRISM_SPARK_SECONDS` (default 60)
and the existing `PRISM_SPARK_MEMORY`: with 8 cores, 6 GB and a 20-minute limit Spark answered in 102 s
(including session start); DuckDB streaming the same file took 16 s. So DuckDB is the faster engine for a
file like this when it fits one machine's disk reads; Spark's value here is that it answers within a
fixed small heap and scales out on the cluster.

Faster big-file SQL (user's choice, 10 Dec 2026, "options 1 and 4", after the 15 GB run showed DuckDB
answering in 16 s against Spark's 53-77 s with 8 cores):

- **DuckDB answers SQL on a Parquet file that would not fit in memory** (`execute_sql_on_disk`,
  `orchestration/tools/sql_tool.py:query_parquet_on_disk`). It reads only the columns and row groups the
  query needs, straight from disk, with a memory limit and spill folder. The pandas recount is not done
  (it would need the whole file), so the answer is "not recounted" and says so. Spark is used when the
  person ticks Run on Spark, when the file is in the S3 store, and for classifiers; every answer still
  names the engine and the reason. This reverses the Stage 2 rule that sent such files to Spark
  automatically. Why Spark at all: one computer needs no cluster, so Spark's value is data that does
  not fit one machine or that already lives in a cluster or object store, and MLlib.
- **A SQL result is kept** (`strategy.RESULTS`, 32 entries, in memory): the same query, on the same file
  (size and modified time unchanged), on the same engine returns the kept rows; the reason says so.
  Never kept: queries with `random` or `now()`, database tables, failures. 0.1 s on the 15 GB file.
- Each answer shows how long it took, below the finding (`seconds`, kept in saved chats).
- Share and gap figures are not worked out for averages, medians, minimums, maximums or prices (they do
  not add up); a bar chart with one row per group is titled by the column, not "sum of".
- **Open a big Parquet file** (card under "Connect a database"): registers by path and opens it. A
  Parquet preview checks only its first row group against the size limit.
- Local Spark limits are `.env` settings: `PRISM_SPARK_CORES`, `PRISM_SPARK_MEMORY`,
  `PRISM_SPARK_SECONDS`; `.env` is loaded before they are read.

## Stage 3: speed and benchmarks (approved 10 Dec 2026, "complete stage 3 fully")

Built:
- `benchmarks/run.py`: each operation per engine on three Parquet sizes through `strategy.run`;
  `benchmarks/baseline.json` and the MLflow experiment `prism-benchmarks`. The classifier on 230
  million rows and up is not timed (Spark trains on every row: hours).
- `benchmarks/answers.py` and `questions*.py`: 92 known-answer questions (the plan says about 100).
  A live run records the model's choices (`plans.json`) and the score (`accuracy.json`); CI replays
  them in its own job (`tests/test_known_answers.py`), with no key and no network.
- `benchmarks/guard.py`: fails if an operation is over 1.5 times the baseline (and 0.3 s). Local only.
- The result cache now covers every analysis tool, not only SQL.
- An idle local Spark session is closed after `PRISM_SPARK_IDLE` seconds (600), Java process included.
- Security fix first: on-disk DuckDB may read only the queried file.

Speed items, decided by measurement on the demo file:
| Item | Measured | Threshold | Decision |
|---|---|---|---|
| Convert uploads to Parquet once | reading the file 0.05 s of a 1.6 s answer | 30% | not built |
| Analysis cache | model comparison 7.2 s, clustering 5.2 s, forecast 2.9 s | 1 s | built |
| Stream the finding | model writes it in 2.5 s (median of 5) | 3 s | not built |
| Persistent DuckDB file | same cost as the Parquet item | | not built |
| More routing rules | model chooses in 0.8 s, 92 of 92 right | | not built |
| Arrow hand-off, profile once, Spark adaptive settings | | | already in place |

Found while measuring, not changed (each needs the user's word):
- About 0.8 s of every answer is a new child process importing pandas and DuckDB (SQL on the demo
  file: 0.17 s in-process, 0.97 s in a child). A warm spare process would remove it. Not in the plan,
  and it touches the sandbox.
- A single classifier on an over-memory Parquet file goes to Spark, which has no time limit for
  training and took 818 s on 10 MB against pandas' 65 s.
