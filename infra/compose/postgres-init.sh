#!/bin/sh
# Runs once on first start of the local Postgres container: roles + database.
set -eu
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres \
  -v migrator_password="${ADP_MIGRATOR_PASSWORD:-migrator}" \
  -v app_password="${ADP_APP_PASSWORD:-app}" \
  -v ops_password="${ADP_OPS_PASSWORD:-ops}" \
  -v dbname=adpilot \
  -f /bootstrap/bootstrap.sql
