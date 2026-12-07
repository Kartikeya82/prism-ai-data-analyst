# Demo script (about 5 minutes)

Three flows. Times in brackets are what each wait took on the development laptop on mains power;
on battery they can double, so plug in.

## Before you start (not shown)

1. Plug in the laptop and close heavy programs. Start Docker Desktop and wait until it says it is running.
2. Terminal 1, repository root: `uvicorn backend.main:app --reload`
3. Terminal 2: `cd frontend`, then `npm run dev`
4. Terminal 3 (flow 3), repository root:
   `MLFLOW_DISABLE_TELEMETRY=true DO_NOT_TRACK=1 mlflow ui --backend-store-uri sqlite:///.prism/mlflow/mlflow.db`
   (PowerShell: set `$env:MLFLOW_DISABLE_TELEMETRY="true"; $env:DO_NOT_TRACK="1"` first.)
5. Create an empty folder for flow 2, for example `C:\prism-inbox`, and keep two small CSV files
   ready elsewhere: the second with one column more than the first.
6. Flow 3, once, so the topic exists before Spark starts:
   `docker compose up -d --wait kafka`
   `python -m streaming.kafka_producer --kind sensor --rate 0 --count 20`
   `docker compose --profile stream up -d consumer`
7. Open http://localhost:5173/app and delete old chats, so the list is clean.

Never show `.env`, the Model menu's add form with a key in it, or your own files.

## Flow 1: from a CSV to a report (about 2.5 minutes)

| Do | Say |
|---|---|
| Load `data/demo_orders.csv` | A made-up order table, 5,000 rows. The file stays on this computer. |
| Ask `perform EDA on this dataset` (3 s) | One question runs the whole exploration, and every figure is recomputed by a second piece of code. |
| Scroll the report; point at "Figures checked" | That badge is the independent check. |
| Ask `show the correlation matrix` (2 s) | The method, Pearson or Spearman, is chosen by a rule, not by the model. |
| Open "Show the code" | The code behind the answer. The AI never writes it. |
| Ask `predict whether an order will be returned` (20 s) | Three models, compared by cross-validation, then scored on rows they never saw. |
| While waiting, explain cross-validation | |
| Ask `explain the best model` (25 s) | It leans on discount and quantity. That says what the model uses, not what causes returns. |
| Press "Download this answer", open the file | One HTML file that works offline. |

## Flow 2: data that arrives by itself (about 1 minute)

| Do | Say |
|---|---|
| Open "Live sources", paste the folder path, press "Watch this folder" | Prism watches a folder on this computer. |
| Copy the first CSV into the folder (4 s) | It is read and typed with no upload. |
| Copy the second CSV in | Prism notices the new column and says so. |
| Press "Ask about this file", ask `describe the data` (4 s) | The arrival is a dataset like any other. |

## Flow 3: a live stream (about 1.5 minutes)

| Do | Say |
|---|---|
| In a terminal: `python -m streaming.kafka_producer --kind sensor --rate 5 --count 600 --drift-after 200` | A producer sends sensor readings to Kafka, five a second, for two minutes. |
| Open "Live stream" in Prism | Spark reads in 10-second batches and appends them to a Delta table. |
| Wait for rows to climb and the new field to be reported | After 200 readings the shape of the data changes, and the stream keeps going. |
| Open the MLflow page, experiment `prism-stream`, and refresh | Each batch is a run, so the log grows while you watch. |

## After the demo

`docker compose --profile stream down`

## If something goes wrong

- A question is not understood: Prism offers "Did you mean"; press it.
- The model provider's rate limit: the questions above are answered by rules and do not call a model.
- The stream panel stays empty: the consumer started before the topic existed. Run the producer, then
  `docker compose --profile stream up -d consumer` again.
