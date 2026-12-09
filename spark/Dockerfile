# Spark 4.0.0 with the S3A connector, for the `spark` compose profile (Stage 2, Week 6).
# Versions match Spark 4.0.0's Hadoop (3.4.1) and the AWS SDK that hadoop-aws 3.4.1 was built against.
FROM apache/spark:4.0.0
USER root
ADD https://repo1.maven.org/maven2/org/apache/hadoop/hadoop-aws/3.4.1/hadoop-aws-3.4.1.jar /opt/spark/jars/
ADD https://repo1.maven.org/maven2/software/amazon/awssdk/bundle/2.24.6/bundle-2.24.6.jar /opt/spark/jars/
RUN chmod 644 /opt/spark/jars/hadoop-aws-3.4.1.jar /opt/spark/jars/bundle-2.24.6.jar
USER spark
