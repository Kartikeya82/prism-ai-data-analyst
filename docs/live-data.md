# Tracking and live data

- **MLflow.** Every answer is recorded as a run in `.prism/mlflow`. View them in Prism (the Runs
  button compares runs) or in MLflow's own page:
  `MLFLOW_DISABLE_TELEMETRY=true DO_NOT_TRACK=1 mlflow ui --backend-store-uri sqlite:///.prism/mlflow/mlflow.db`
  from the repository root (http://localhost:5000). The two variables keep MLflow's own page from
  sending usage data; its built-in Assistant is not used by Prism.
- **Watched folder.** In the workspace, Live sources, name a folder: CSV, Parquet and JSON files
  that land in it are loaded, and column changes are shown.
- **API polling.** Live sources, give a JSON address and an interval. Prism makes a plain GET to
  that one address and keeps the data on this computer.
- **Kafka stream.** Simulated live events flow Kafka, then Spark, then a Delta table that Prism
  reads. Needs Docker Desktop running. From the repository root, in this order (the producer
  creates the topic, and the Spark consumer stops if the topic does not exist yet):

  ```bash
  # 1. Start Kafka and wait until it is healthy.
  docker compose up -d --wait kafka

  # 2. Send a few events. This creates the topic.
  python -m streaming.kafka_producer --kind sensor --rate 0 --count 20

  # 3. Start Spark. It reads the topic in 10-second batches and writes a Delta table.
  docker compose --profile stream up -d consumer

  # 4. Send a steady stream. After 200 events it adds a new field to trigger the drift alert.
  python -m streaming.kafka_producer --kind sensor --rate 5 --count 600 --drift-after 200
  ```

  Then open the workspace and expand **Live stream** in the left column:

  - **Rows, Batches and Latency** grow about every 10 seconds, and the **live** badge shows while
    batches keep arriving (it changes to stopped after a minute with none).
  - **Schema drift** appears once a batch carries a field that the stream did not have before.
  - **Ask about this stream** turns the Delta table into an ordinary dataset, so you can ask
    questions such as "what is the average temperature by sensor?".
  - Each batch is also recorded as a run named "batch N" in MLflow's `prism-stream` experiment.

  Use `--kind transaction` for sales-like events instead of sensor readings. The first start
  pulls images and can take a few minutes. To stop, press Ctrl+C in the producer's terminal,
  then run `docker compose --profile stream down`. The stream data is kept in `.prism/stream`;
  delete that folder to start from nothing. The end-to-end test is `pytest -m integration`.
