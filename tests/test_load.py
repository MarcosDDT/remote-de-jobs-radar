from __future__ import annotations

import pytest

from conftest import load_fixture
from jobs_tracker.load import dedupe, ensure_schema, upsert_jobs
from jobs_tracker.sources import RawJob


def job(job_id: str, **payload) -> RawJob:
    return RawJob("remoteok", job_id, {"id": job_id, **payload})


# --------------------------- pure unit tests ------------------------------- #


def test_dedupe_keeps_last_occurrence_per_key():
    batch = [job("1", v=1), job("2", v=1), job("1", v=2)]

    result = dedupe(batch)

    assert len(result) == 2
    assert {j.source_job_id: j.payload["v"] for j in result} == {"1": 2, "2": 1}


def test_dedupe_same_id_in_different_sources_is_not_a_duplicate():
    batch = [RawJob("remoteok", "1", {}), RawJob("arbeitnow", "1", {})]
    assert len(dedupe(batch)) == 2


# ------------------------ integration (Postgres) --------------------------- #


def rows(conn):
    return conn.execute(
        "SELECT source, source_job_id, payload, first_seen_at, last_seen_at "
        "FROM raw.job_postings ORDER BY source, source_job_id"
    ).fetchall()


@pytest.mark.integration
def test_ensure_schema_is_idempotent(pg_conn):
    ensure_schema(pg_conn)
    ensure_schema(pg_conn)  # second run must not fail


@pytest.mark.integration
def test_upsert_inserts_new_postings(pg_conn):
    body = load_fixture("remoteok.json")
    jobs = [RawJob("remoteok", str(item["id"]), item) for item in body[1:]]

    assert upsert_jobs(pg_conn, jobs) == 3

    stored = rows(pg_conn)
    assert len(stored) == 3
    # jsonb round-trip keeps the original document
    assert stored[0][2] == body[1]


@pytest.mark.integration
def test_upsert_updates_payload_and_last_seen_but_keeps_first_seen(pg_conn):
    upsert_jobs(pg_conn, [job("1", title="old")])
    (_, _, _, first_seen_1, last_seen_1) = rows(pg_conn)[0]

    upsert_jobs(pg_conn, [job("1", title="new")])
    stored = rows(pg_conn)

    assert len(stored) == 1
    (_, _, payload, first_seen_2, last_seen_2) = stored[0]
    assert payload["title"] == "new"
    assert first_seen_2 == first_seen_1
    assert last_seen_2 > last_seen_1


@pytest.mark.integration
def test_upsert_with_duplicates_in_batch(pg_conn):
    page1 = load_fixture("arbeitnow_page1.json")["data"]
    page2 = load_fixture("arbeitnow_page2.json")["data"]
    jobs = [RawJob("arbeitnow", item["slug"], item) for item in page1 + page2]

    assert upsert_jobs(pg_conn, jobs) == 3  # 4 items, 1 repeated

    stored = {r[1]: r[2] for r in rows(pg_conn)}
    # the later copy (page 2, mentions dbt) wins
    assert "dbt" in stored["data-engineer-m-w-d-remote-datenwerk-gmbh-berlin-412233"]["description"]


@pytest.mark.integration
def test_upsert_empty_batch_is_a_noop(pg_conn):
    assert upsert_jobs(pg_conn, []) == 0
    assert rows(pg_conn) == []
