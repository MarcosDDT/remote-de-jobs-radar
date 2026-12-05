#!/bin/sh
# Runs once, the first time the container starts with an empty data volume.
# The official postgres image executes every *.sh / *.sql file in
# /docker-entrypoint-initdb.d in alphabetical order, as the POSTGRES_USER.
set -eu

echo "Creating database '${JOBS_DB}'..."
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres <<-SQL
	CREATE DATABASE "${JOBS_DB}";
SQL
