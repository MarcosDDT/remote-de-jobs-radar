"""Twice-daily ELT for remote Data Engineering jobs.

extract_load[remoteok, arbeitnow]  ->  dbt_build  ->  notify

- extract_load is mapped dynamically: one task instance per source, run in
  parallel and retried independently.
- dbt_build uses trigger_rule="all_done": it runs even if one source failed,
  so a broken API never blocks the data we did get from the other.
"""

from __future__ import annotations

import logging
from datetime import timedelta

import pendulum
from airflow.sdk import dag, task

log = logging.getLogger(__name__)

SOURCES = ["remoteok", "arbeitnow"]
DBT_DIR = "/opt/airflow/dbt"
DBT_BIN = "/opt/dbt-venv/bin/dbt"  # isolated venv, see Dockerfile


@dag(
    dag_id="remote_de_jobs",
    description="Fetch remote DE jobs, model them with dbt and alert new matches",
    schedule="0 9,18 * * *",  # 09:00 and 18:00, interpreted in start_date's timezone
    start_date=pendulum.datetime(2026, 12, 1, tz="Europe/Madrid"),
    catchup=False,  # do not backfill runs missed while the stack was down
    max_active_runs=1,  # never overlap two runs writing the same tables
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=5),
        "retry_exponential_backoff": True,
    },
    tags=["elt", "jobs"],
)
def remote_de_jobs():
    @task(max_active_tis_per_dagrun=len(SOURCES))
    def extract_load(source: str) -> int:
        # Heavy imports live inside the task so the DAG file parses fast.
        from airflow.providers.postgres.hooks.postgres import PostgresHook

        from jobs_tracker.pipeline import extract_load as run_extract_load

        conn = PostgresHook(postgres_conn_id="jobs_db").get_conn()
        try:
            loaded = run_extract_load(source, conn)
        finally:
            conn.close()
        log.info("%s: %d postings upserted", source, loaded)
        return loaded

    @task.bash(trigger_rule="all_done")
    def dbt_build() -> str:
        # build = seed + run + test in DAG order; a failing test stops downstream
        # models. Freshness runs afterwards and fails the task if raw data is stale.
        return f"cd {DBT_DIR} && {DBT_BIN} build && {DBT_BIN} source freshness"

    # Default trigger rule (all_success): if dbt failed, the marts may be stale
    # or broken, so no alerts are sent from them.
    @task
    def notify() -> int:
        from airflow.providers.postgres.hooks.postgres import PostgresHook

        from jobs_tracker.notify import notify as send_notifications

        conn = PostgresHook(postgres_conn_id="jobs_db").get_conn()
        try:
            return send_notifications(conn)
        finally:
            conn.close()

    extract_load.expand(source=SOURCES) >> dbt_build() >> notify()


remote_de_jobs()
