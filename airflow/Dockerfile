FROM apache/airflow:2.10.2

USER root

# Install OS dependencies required by Spark
RUN apt-get update && apt-get install -y \
    openjdk-17-jdk \
    procps \
    curl \
 && apt-get clean \
 && rm -rf /var/lib/apt/lists/*

# Set Java environment
ENV JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64
ENV PATH=$JAVA_HOME/bin:$PATH

# Install Spark client
ENV SPARK_HOME=/opt/spark
ENV PATH=$SPARK_HOME/bin:$PATH

RUN curl -L https://archive.apache.org/dist/spark/spark-3.5.1/spark-3.5.1-bin-hadoop3.tgz \
    | tar -xz -C /opt/ \
 && mv /opt/spark-3.5.1-bin-hadoop3 /opt/spark \
 && chown -R airflow:root /opt/spark

USER airflow
