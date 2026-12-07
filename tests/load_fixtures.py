"""Load the API fixtures through the real extractors and loader (used by CI)."""

from __future__ import annotations

from conftest import FakeResponse, FakeSession, load_fixture
from jobs_tracker.db import connect
from jobs_tracker.load import ensure_schema, upsert_jobs
from jobs_tracker.sources import fetch_arbeitnow, fetch_remoteok


def main() -> None:
    remoteok = FakeSession([FakeResponse(load_fixture("remoteok.json"))])
    arbeitnow = FakeSession(
        [FakeResponse(load_fixture(f"arbeitnow_page{page}.json")) for page in (1, 2)]
    )
    jobs = fetch_remoteok(remoteok) + fetch_arbeitnow(arbeitnow, sleep=lambda _: None)
    with connect() as conn:
        ensure_schema(conn)
        print(f"Loaded {upsert_jobs(conn, jobs)} fixture postings")


if __name__ == "__main__":
    main()
