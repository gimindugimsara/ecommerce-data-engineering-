#!/usr/bin/env bash
set -euo pipefail

createdb --username "$POSTGRES_USER" --owner "$POSTGRES_USER" airflow
