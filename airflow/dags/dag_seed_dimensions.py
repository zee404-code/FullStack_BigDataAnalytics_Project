from airflow import DAG
from airflow.operators.bash import BashOperator
from datetime import datetime

with DAG(
    dag_id="seed_dimensions_once",
    start_date=datetime(2025, 1, 1),
    schedule=None,
    catchup=False,
    tags=["flashsale"],
) as dag:

    seed = BashOperator(
        task_id="seed_dims",
        bash_command="echo 'Dimensions are seeded by generator on first run.'"
    )
