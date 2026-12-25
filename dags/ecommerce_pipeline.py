"""Daily Airflow workflow for the e-commerce ETL pipeline."""

from datetime import datetime, timedelta

from airflow.sdk import DAG
from airflow.providers.standard.operators.python import PythonOperator

from src.main import (
    extract_source_data,
    generate_source_data,
    load_processed_data,
    run_post_load_quality_checks,
    transform_source_data,
    validate_processed_data,
)

# Retry failed tasks twice, with a short pause between attempts.
DEFAULT_ARGS = {
    "owner": "ecommerce-data-engineering",
    "depends_on_past": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
}

# Pipeline runs share the same processed files, so keep them from overlapping.
with DAG(
    dag_id="ecommerce_pipeline",
    description="Generate, validate, and load daily e-commerce sales data",
    default_args=DEFAULT_ARGS,
    start_date=datetime(2025, 1, 1),
    schedule="@daily",
    catchup=False,
    max_active_runs=1,
    tags=["ecommerce", "etl"],
) as dag:
    generate_data = PythonOperator(
        task_id="generate_source_data",
        python_callable=generate_source_data,
    )
    extract_data = PythonOperator(
        task_id="extract_source_data",
        python_callable=extract_source_data,
    )
    transform_data = PythonOperator(
        task_id="transform_and_save_processed_data",
        python_callable=transform_source_data,
    )
    validate_data = PythonOperator(
        task_id="validate_processed_data",
        python_callable=validate_processed_data,
    )
    load_data = PythonOperator(
        task_id="upsert_postgresql_warehouse",
        python_callable=load_processed_data,
    )
    quality_checks = PythonOperator(
        task_id="run_post_load_quality_checks",
        python_callable=run_post_load_quality_checks,
    )

    # Keep validation ahead of loading, then check the database after the upserts.
    (
        generate_data
        >> extract_data
        >> transform_data
        >> validate_data
        >> load_data
        >> quality_checks
    )
