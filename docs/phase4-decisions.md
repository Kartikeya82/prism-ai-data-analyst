# Phase 4 decisions (Plan v2: MLflow, live data, Kafka)

Plan v2 (`Implementation Plan v2 Restructured Phase Order.pdf`, 6 Dec 2026) puts Advanced Features
before Polish: Phase 4 is Weeks 17-23, and the old Phase 4 (reports, demo flows, README) becomes
Phase 5 (Weeks 24-27). Phases 1-3 are unchanged. v2's stack lines (Phi-4 Tier 2, Gemini Tier 3) are
out of date; the real stack is in CLAUDE.md. v2's "clustering" in Weeks 14-15 is not in the first
plan and is not built.

## Week 17: MLflow setup and automatic logging

- `orchestration/tracking/mlflow_logger.py`; `graph.run()` hands each finished run to it.
- Every answered question is one run in experiment `prism`: parameters `dataset_id`, `query`,
  `llm_tier` (the models that really ran, or `none` when rules did everything); metrics `row_count`,
  `null_pct`, `result_rows`, and up to 20 correlation coefficients (`r_x__y`); tags `prism.tool`,
  `prism.method`, `prism.validation`, `prism.planned_by`, `prism.plot_format`; the plots as PNG
  artefacts, and `answer.json` (finding, citation, code, validation).
- Store: `.prism/mlflow/` holds `mlflow.db` (SQLite) and `artifacts/`. MLflow 3.18 refuses its old
  file store ("maintenance mode"), so SQLite is used; it is still local files only. View with
  `mlflow ui --backend-store-uri sqlite:///<repo>/.prism/mlflow/mlflow.db` (port 5000).
- Telemetry is switched off (data stays local) inside Prism. A separately started `mlflow ui` needs
  `MLFLOW_DISABLE_TELEMETRY=true DO_NOT_TRACK=1` set in its own shell (the README says so); its
  built-in Assistant is not used. Logging runs on one background thread; a failure is
  written to the log and never reaches the answer. Answers that skip the graph ("why did you use
  that method?", a question Prism cannot read) are not logged.
- Plots: PNG through `kaleido` (needs Chrome or Edge). If the export fails, the Plotly JSON is
  stored instead and `prism.export_warning` says why. A full EDA keeps its charts in its sections; the first 6 are
  logged and `prism.plots_skipped` says how many were left out.
- A failed log cannot be shown on its own answer (it happens after the answer returns). Week 18
  can decide whether that needs a visible badge.
- Tests never write to `.prism` (`tests/conftest.py` switches logging off); `tests/test_tracking.py`
  reads the runs back.

## Week 18: comparing runs

- `GET /runs` (newest first, with badges from the run's tags and the number of runs not saved) and
  `GET /runs/compare?ids=a,b[,c]` (two or three runs; the metrics that differ are listed).
  `backend/api/runs.py`; read only.
- Badges: "Validated" (or "Check: warn/fail"), "Method: <name>", "Planned by rules / a model".
- The header has a Runs button. It shows "N not saved" when the logger failed N times since the
  backend started (the count is per process and resets on a restart). The list reloads each time the
  menu opens.
- The plan's raw footage item is yours to record; no code.

## Week 19: folder watcher

- `backend/data/folder_watcher.py` (watchdog), `backend/data/sources.py` (the `sources` and
  `source_events` tables in `.prism/prism.db`), `backend/data/ingest.py` (copy, schema, registry:
  the same steps as an upload), `backend/api/sources.py`.
- A CSV, Parquet or JSON file created in, or moved into, the nominated folder is read once its size
  has stopped changing for a second (up to 60 s), so a file still being written is not read half
  done. Files starting with `.` or `~` and other types are ignored. Not recursive.
- Each arrival is an ordinary dataset. The panel shows the rows and what changed in the columns
  since the previous arrival from that folder (added, removed, retyped). A file that cannot be read
  is shown as an error in the list, not raised.
- Watching resumes after a backend restart (`lifespan` in `backend/main.py`). Stopping a source
  deletes its history, not the datasets that came from it.
- UI: "Live sources" in the left rail; the list refreshes every 5 seconds; "Ask about this file"
  opens a chat on it. `GET /datasets/{id}` was added for that.

## Week 20: REST API polling (the first outgoing request; approved by the user, 6 Dec 2026)

- `backend/data/api_poller.py`, `POST /sources/api {url, interval}`. The user nominates the address;
  Prism polls only that. Limits, all in code and tested: GET only; no login, cookies or body; no
  redirects; https, or http to this computer only; no user name in the address; 10 second timeout;
  answer capped at 50 MB; interval 10 seconds to 24 hours. Nothing is sent but the GET, and what
  comes back is stored only in `.prism`. This is the one exception to "nothing leaves the machine".
- The JSON becomes a table: a list of records, or the first list of records inside an object
  (`pandas.json_normalize`; nested lists and objects stay as text). One dataset per schema version:
  the same columns replace the dataset's file in place (no pile of snapshots); different columns
  make a new dataset and an event that shows "Columns changed" with what was added, removed or
  retyped.
- A problem (unreachable, error status, not JSON, not records) is an event in the list; the same
  problem again only refreshes its time. Polling resumes after a restart.
- A nominated address that points at an internal machine is allowed: the user typed it.

## Week 21: Kafka producer

- `docker-compose.yml`: one `confluentinc/cp-kafka:7.7.1` broker in KRaft mode (no ZooKeeper), bound
  to `127.0.0.1:9092` so only this computer can reach it. Other containers use `kafka:29092`.
  Start it with `docker compose up -d kafka`.
- `streaming/kafka_producer.py` (`python -m streaming.kafka_producer --kind sensor|transaction
  --rate 5 --count 0 --seed 42 --drift-after N`) sends JSON events to the topic `prism-events`. With
  `--drift-after` it adds one field partway through (`firmware` or `channel`), which the Week 22
  consumer must flag. Events are reproducible from the seed (apart from the timestamp).
- Uses `confluent-kafka` over IPv4 (`localhost` resolves to `::1` first on Windows, which Docker
  does not publish). Exits non-zero if the broker never answers.
- Checked by sending 20 events and reading them back with `kafka-console-consumer`.
- Added packages (user approved): `confluent-kafka`, and `deltalake` for Week 23.

## Week 22: Spark consumer (Docker), Delta table

- Spark runs only in Docker (user's choice, 6 Dec 2026: the host has Java 8 only, and Spark writing
  Delta on Windows needs Hadoop's winutils). `streaming/Dockerfile` is `apache/spark:4.0.0-python3`
  with the Kafka and Delta connectors (`spark-sql-kafka-0-10_2.13:4.0.0`, `delta-spark_2.13:4.0.0`)
  resolved at build time, so running it downloads nothing. `.dockerignore` keeps the build context
  to the three `streaming/` files.
- `streaming/kafka_consumer.py`: Structured Streaming from `prism-events`, micro-batches every
  `BATCH_SECONDS` (default 10, set in `.env` or the shell), appended to a Delta table at
  `.prism/stream/delta/events`; a checkpoint beside it. `KIND=sensor|transaction` picks the fixed
  schema (set `STREAM_KIND`); the optional drift columns (`firmware`, `channel`) are in the schema,
  null until the stream sends them.
- Each batch also appends one line to `.prism/stream/batches.jsonl`: batch id, time, rows, latency
  (age of the newest event when the batch finished), whether the batch carried fields the stream is
  not expected to (`schema_drift`) and their names. The logic is `streaming/batch_stats.py`, pure
  Python and unit-tested without Spark. Prism reads this file in Week 23 and logs each line to MLflow
  from the backend (one writer for the MLflow store, none inside the container).
- Start: `docker compose up -d kafka`, then `docker compose --profile stream up -d consumer`, then
  the producer. Checked: 30 events with drift after 15, then 100 live events at 5 a second gave
  batches of 30 (drift flagged), 11, 50 and 39 rows, and 130 rows in the Delta table, read from the
  host with `deltalake`.

## Week 23: live panel, MLflow per batch, end-to-end test

- `backend/data/stream.py`, `backend/api/stream.py`: `GET /stream/summary` (recent batches, totals,
  seconds since the last batch, `running`, drift and the new field names) and `POST /stream/snapshot`
  (reads the Delta table with `deltalake`, no Java, newest 200,000 rows, makes a dataset).
- Each batch the consumer logs is recorded as a run in the experiment `prism-stream` (metrics
  `row_count`, `latency_s`; tags `prism.batch_id`, `prism.schema_drift`, `prism.new_fields`). The
  backend does it, on a 5-second loop started in `lifespan`, not Spark: one writer for the MLflow
  store. The count already logged is kept in `.prism/stream/logged.txt`, so a restart logs nothing
  twice.
- UI: "Live stream" in the left rail: a live badge, rows, batches, latency, a line of rows per
  batch, a drift notice naming the new fields, and "Ask about this stream". Updates by polling every
  5 seconds (no WebSockets).
- `tests/integration/test_stream_e2e.py` (marker `integration`, left out of the default run): real
  Kafka and Spark containers, a throwaway topic and data folder; 40 events with drift after 25 ->
  `/stream/summary` shows 40 rows and the `firmware` drift -> 40 rows across the MLflow batch runs
  -> a snapshot of 40 rows. Passed on Windows with Docker Desktop in 27 seconds (image already
  built). CI runs it only by hand (`workflow_dispatch`, job `stream`).
- Checked in the browser against the real backend with a running stream; the data from those runs
  was removed afterwards.
