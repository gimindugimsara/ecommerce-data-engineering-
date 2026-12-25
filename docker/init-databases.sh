#!/usr/bin/env bash
set -euo pipefail

# PostgreSQL runs this only when it first creates the data volume.
# Keep Airflow metadata separate from the ecommerce warehouse database.
createdb --username "$POSTGRES_USER" --owner "$POSTGRES_USER" airflow
