"""Glue: extract one source and load it. Called by the CLI and the Airflow DAG."""

from __future__ import annotations

from typing import Any

from jobs_tracker.load import ensure_schema, upsert_jobs
from jobs_tracker.sources import fetch


def extract_load(source: str, conn: Any) -> int:
    """Fetch every posting of `source` and upsert it into raw.job_postings."""
    jobs = fetch(source)
    ensure_schema(conn)
    return upsert_jobs(conn, jobs)
