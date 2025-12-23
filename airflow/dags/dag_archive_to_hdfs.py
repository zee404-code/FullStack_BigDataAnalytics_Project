import textwrap
from airflow import DAG
from airflow.operators.bash import BashOperator
from datetime import datetime

with DAG(
    dag_id="archive_to_hdfs",
    start_date=datetime(2025, 1, 1),
    schedule_interval="@hourly",  # Adjust as needed; e.g., "* * * * *" for per-minute, but hourly fits archiving better
    catchup=False,
    tags=["flashsale"],
) as dag:
    spark_archive = BashOperator(
        task_id="spark_archive_mongo_to_hdfs",
        bash_command=textwrap.dedent("""\
            /opt/spark/bin/spark-submit \
            --master spark://spark-master:7077 \
            --conf spark.pyspark.python=/usr/bin/python3 \
            --conf spark.pyspark.driver.python=/usr/bin/python3 \
            --conf spark.mongodb.read.connection.uri=mongodb://root:rootpass@mongo:27017/flashsale?authSource=admin \
            --packages org.mongodb.spark:mongo-spark-connector_2.12:10.3.0 \
            /opt/spark/jobs/archive_mongo_to_hdfs.py
        """),
    )
