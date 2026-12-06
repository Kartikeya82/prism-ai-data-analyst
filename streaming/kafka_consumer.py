"""Reads the Kafka topic with Spark Structured Streaming in micro-batches, appends every batch to a
Delta table, and writes one line about each batch to a log that Prism reads.

Runs inside the Docker image in streaming/Dockerfile; settings come from the environment:
KAFKA_BOOTSTRAP, TOPIC, KIND (sensor|transaction), BATCH_SECONDS (default 10), DATA_DIR.
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql import types as T

from streaming.batch_stats import summarise

SCHEMAS = {
    "sensor": T.StructType(
        [
            T.StructField("event_id", T.LongType()),
            T.StructField("sensor_id", T.StringType()),
            T.StructField("ts", T.StringType()),
            T.StructField("temperature", T.DoubleType()),
            T.StructField("humidity", T.DoubleType()),
            T.StructField("pressure", T.DoubleType()),
            T.StructField("firmware", T.StringType()),  # absent until the stream drifts
        ]
    ),
    "transaction": T.StructType(
        [
            T.StructField("event_id", T.LongType()),
            T.StructField("account_id", T.StringType()),
            T.StructField("ts", T.StringType()),
            T.StructField("amount", T.DoubleType()),
            T.StructField("currency", T.StringType()),
            T.StructField("merchant_category", T.StringType()),
            T.StructField("status", T.StringType()),
            T.StructField("channel", T.StringType()),
        ]
    ),
}


def main() -> None:
    kind = os.environ.get("KIND", "sensor")
    data = Path(os.environ.get("DATA_DIR", "/data"))
    seconds = int(os.environ.get("BATCH_SECONDS", "10"))
    log_path = data / "batches.jsonl"
    data.mkdir(parents=True, exist_ok=True)

    spark = (
        SparkSession.builder.appName("prism-stream")
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config(
            "spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog"
        )
        .config("spark.sql.shuffle.partitions", "2")
        .config("spark.ui.enabled", "false")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")

    raw = (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", os.environ.get("KAFKA_BOOTSTRAP", "kafka:29092"))
        .option("subscribe", os.environ.get("TOPIC", "prism-events"))
        .option("startingOffsets", "earliest")
        .load()
        .select(F.col("value").cast("string").alias("json"))
    )

    def handle(batch, batch_id: int) -> None:
        batch.persist()
        rows = batch.count()
        if rows == 0:
            batch.unpersist()
            return
        parsed = batch.select(F.from_json("json", SCHEMAS[kind]).alias("e")).select("e.*")
        parsed = parsed.withColumn("event_time", F.to_timestamp("ts"))
        fields = {
            r[0]
            for r in batch.select(F.explode(F.map_keys(F.from_json("json", "map<string,string>"))))
            .distinct()
            .collect()
        }
        newest = parsed.agg(F.max("event_time")).collect()[0][0]
        parsed.write.format("delta").mode("append").save(str(data / "delta" / "events"))
        now = datetime.now(timezone.utc)
        if newest is not None and newest.tzinfo is None:
            newest = newest.replace(tzinfo=timezone.utc)
        line = summarise(batch_id, rows, newest, now, fields, kind)
        with log_path.open("a", encoding="utf-8") as out:
            out.write(json.dumps(line) + "\n")
        batch.unpersist()

    query = (
        raw.writeStream.foreachBatch(handle)
        .option("checkpointLocation", str(data / "checkpoint"))
        .trigger(processingTime=f"{seconds} seconds")
        .start()
    )
    query.awaitTermination()


if __name__ == "__main__":
    main()
