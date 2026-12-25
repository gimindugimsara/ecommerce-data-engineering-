#!/usr/bin/env bash
set -euo pipefail

airflow db migrate

if airflow users list --output json | python -c '
import json
import sys

users = json.load(sys.stdin)
username = sys.argv[1]
sys.exit(0 if any(user.get("username") == username for user in users) else 1)
' "$_AIRFLOW_WWW_USER_USERNAME"; then
    echo "Airflow admin user already exists."
else
    airflow users create \
        --username "$_AIRFLOW_WWW_USER_USERNAME" \
        --password "$_AIRFLOW_WWW_USER_PASSWORD" \
        --firstname "$_AIRFLOW_WWW_USER_FIRSTNAME" \
        --lastname "$_AIRFLOW_WWW_USER_LASTNAME" \
        --role Admin \
        --email "$_AIRFLOW_WWW_USER_EMAIL"
fi
