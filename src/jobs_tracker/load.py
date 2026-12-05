"""Load raw postings into Postgres with an idempotent upsert.

Works with any DB-API connection from psycopg2 or psycopg 3: it only uses
cursor.execute / cursor.executemany with %s placeholders.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable
from importlib.resources import files
from typing import Any

from jobs_tracker.sources import RawJob

log = logging.getLogger(__name__)

UPSERT_SQL = """
INSERT INTO raw.job_postings (source, source_job_id, payload, first_seen_at, last_seen_at)
VALUES (%s, %s, %s::jsonb, now(), now())
ON CONFLICT (source, source_job_id) DO UPDATE
SET payload      = EXCLUDED.payload,
    last_seen_at = EXCLUDED.last_seen_at
"""


def ddl() -> str:
    return files("jobs_tracker").joinpath("ddl.sql").read_text(encoding="utf-8")


def ensure_schema(conn: Any) -> None:
    """Create schemas/tables if missing (idempotent)."""
    with conn.cursor() as cur:
        cur.execute(ddl())
    conn.commit()


def dedupe(jobs: Iterable[RawJob]) -> list[RawJob]:
    """Keep one posting per (source, source_job_id); the last occurrence wins.

    APIs sometimes repeat an item (e.g. it shifts between pages while we
    paginate). A multi-row INSERT ... ON CONFLICT that touches the same key
    twice fails with "ON CONFLICT DO UPDATE command cannot affect row a second
    time". executemany sends one statement per row so it would not fail, but
    deduping keeps the batch correct whatever the insert strategy and avoids
    writing the same row twice.
    """
    unique: dict[tuple[str, str], RawJob] = {}
    for job in jobs:
        unique[(job.source, job.source_job_id)] = job
    return list(unique.values())


def upsert_jobs(conn: Any, jobs: Iterable[RawJob]) -> int:
    """Insert new postings, refresh payload + last_seen_at of known ones.

    Runs in a single transaction: either the whole batch lands or none of it.
    Returns the number of distinct postings written.
    """
    batch = dedupe(jobs)
    if not batch:
        log.info("nothing to load")
        return 0

    rows = [
        (job.source, job.source_job_id, json.dumps(job.payload, ensure_ascii=False))
        for job in batch
    ]
    try:
        with conn.cursor() as cur:
            cur.executemany(UPSERT_SQL, rows)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    log.info("upserted %d postings", len(rows))
    return len(rows)
