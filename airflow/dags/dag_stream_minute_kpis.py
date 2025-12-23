from airflow import DAG
from airflow.operators.bash import BashOperator
from datetime import datetime

with DAG(
    dag_id="compute_minute_kpis",
    start_date=datetime(2025, 1, 1),
    schedule_interval="* * * * *",
    catchup=False,
    tags=["flashsale"],
) as dag:

    spark_compute = BashOperator(
        task_id="spark_compute_minute_kpis",
        bash_command="""
/opt/spark/bin/spark-submit \
--master spark://spark-master:7077 \
--packages org.mongodb.spark:mongo-spark-connector_2.12:3.0.2 \
/opt/spark/jobs/compute_minute_kpis.py
""",
    )

