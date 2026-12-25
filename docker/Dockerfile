
FROM apache/airflow:3.4.1-python3.14

ARG AIRFLOW_VERSION=3.4.1
ARG PYTHON_VERSION=3.14

COPY requirements.txt /requirements.txt

# Use Airflow's matching constraints to keep project dependencies compatible.
RUN pip install --no-cache-dir \
    --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-${AIRFLOW_VERSION}/constraints-${PYTHON_VERSION}.txt" \
    -r /requirements.txt
