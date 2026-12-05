"""Connection helper for running the loader outside Airflow (CLI, tests).

Inside Airflow the connection comes from the `jobs_db` Airflow connection instead.
"""

from __future__ import annotations

import os
from typing import Any


def dsn_from_env(dbname: str | None = None) -> str:
    """JOBS_DB_DSN if set, otherwise built from the same variables as .env."""
    if dbname is None and (dsn := os.environ.get("JOBS_DB_DSN")):
        return dsn
    parts = {
        "host": os.environ.get("POSTGRES_HOST", "127.0.0.1"),
        "port": os.environ.get("POSTGRES_HOST_PORT", "5433"),
        "user": os.environ.get("POSTGRES_USER", "radar"),
        "password": os.environ.get("POSTGRES_PASSWORD", ""),
        "dbname": dbname or os.environ.get("JOBS_DB", "jobs"),
    }
    return " ".join(f"{k}={v}" for k, v in parts.items() if v)


def connect(dsn: str | None = None, **kwargs: Any) -> Any:
    """Open a connection with psycopg 3, falling back to psycopg2."""
    dsn = dsn or dsn_from_env()
    try:
        import psycopg
    except ImportError:
        import psycopg2

        return psycopg2.connect(dsn, **kwargs)
    return psycopg.connect(dsn, **kwargs)
