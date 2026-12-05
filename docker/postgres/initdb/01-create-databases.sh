#!/bin/sh
# Creates the application databases.
#
# The official postgres image runs every *.sh / *.sql file in
# /docker-entrypoint-initdb.d automatically, but ONLY on first start (empty
# data volume). The script is idempotent, so on an existing volume it can be
# re-run safely with `make db-init`.
set -eu

for db in "${JOBS_DB}" "${AIRFLOW_DB}"; do
  echo "Ensuring database '${db}' exists..."
  # Postgres has no CREATE DATABASE IF NOT EXISTS: build the statement only
  # when the database is missing and execute it with \gexec.
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
    -v db="$db" <<-'SQL'
	SELECT format('CREATE DATABASE %I', :'db')
	WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'db')
	\gexec
SQL
done
