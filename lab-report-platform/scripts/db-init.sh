#!/bin/sh
set -e
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v pw="$APP_PASSWORD" <<'SQL'
CREATE ROLE lab_app LOGIN PASSWORD :'pw';
SQL
