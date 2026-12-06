# Spark 4.0 with the Kafka and Delta connectors baked in, so nothing is downloaded when it runs.
# Build from the repository root: docker compose build consumer
FROM apache/spark:4.0.0-python3
USER root
RUN mkdir -p /opt/ivy /app/streaming && chown -R spark /opt/ivy /app
USER spark
ENV PACKAGES=org.apache.spark:spark-sql-kafka-0-10_2.13:4.0.0,io.delta:delta-spark_2.13:4.0.0
# Running any job once resolves the packages into the image.
RUN echo 'print("ready")' > /tmp/noop.py \
 && /opt/spark/bin/spark-submit --conf spark.jars.ivy=/opt/ivy --packages $PACKAGES /tmp/noop.py
COPY --chown=spark streaming/__init__.py streaming/batch_stats.py streaming/kafka_consumer.py /app/streaming/
ENV PYTHONPATH=/app
ENTRYPOINT ["/bin/sh", "-c", "exec /opt/spark/bin/spark-submit --conf spark.jars.ivy=/opt/ivy --packages $PACKAGES /app/streaming/kafka_consumer.py"]
