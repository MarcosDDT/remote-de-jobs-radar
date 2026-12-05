from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
TEST_DB = "jobs_test"


def load_fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class FakeResponse:
    def __init__(self, body: Any, status: int = 200):
        self._body = body
        self.status_code = status

    def json(self) -> Any:
        return self._body

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            import requests

            raise requests.HTTPError(f"HTTP {self.status_code}")


class FakeSession:
    """Stands in for requests.Session: returns queued responses, records calls."""

    def __init__(self, responses: list[FakeResponse]):
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def get(self, url: str, params: dict[str, Any] | None = None, timeout: float | None = None):
        self.calls.append({"url": url, "params": params, "timeout": timeout})
        return self._responses.pop(0)


# --------------------------------------------------------------------------- #
# Integration fixtures: a throwaway `jobs_test` database on the local Postgres.
# --------------------------------------------------------------------------- #


@pytest.fixture(scope="session")
def pg_dsn() -> str:
    """DSN of the test database, created on the fly. Skips if Postgres is down."""
    psycopg = pytest.importorskip("psycopg")
    from jobs_tracker.db import dsn_from_env

    if dsn := os.environ.get("TEST_DB_DSN"):
        return dsn

    try:
        with psycopg.connect(dsn_from_env("postgres"), autocommit=True, connect_timeout=3) as admin:
            exists = admin.execute("SELECT 1 FROM pg_database WHERE datname = %s", (TEST_DB,))
            if exists.fetchone() is None:
                admin.execute(f'CREATE DATABASE "{TEST_DB}"')
    except psycopg.OperationalError as exc:
        pytest.skip(f"Postgres not reachable ({exc}); run `make up` first")
    return dsn_from_env(TEST_DB)


@pytest.fixture
def pg_conn(pg_dsn: str):
    """Fresh connection with empty tables for each test."""
    import psycopg

    from jobs_tracker.load import ensure_schema

    with psycopg.connect(pg_dsn) as conn:
        ensure_schema(conn)
        conn.execute("TRUNCATE raw.job_postings, ops.notified_jobs")
        conn.commit()
        yield conn
