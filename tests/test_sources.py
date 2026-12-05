from __future__ import annotations

import pytest

from conftest import FakeResponse, FakeSession, load_fixture
from jobs_tracker import sources


def test_remoteok_drops_legal_notice_and_keeps_payload_untouched():
    body = load_fixture("remoteok.json")
    session = FakeSession([FakeResponse(body)])

    jobs = sources.fetch_remoteok(session)

    assert [j.source_job_id for j in jobs] == ["1093001", "1093002", "1093003"]
    assert all(j.source == "remoteok" for j in jobs)
    assert all("legal" not in j.payload for j in jobs)
    # ELT: payload is the exact object the API returned
    assert jobs[0].payload == body[1]
    assert session.calls[0]["url"] == sources.REMOTEOK_URL
    assert session.calls[0]["timeout"] == sources.REQUEST_TIMEOUT


def test_remoteok_rejects_unexpected_shape():
    session = FakeSession([FakeResponse({"error": "rate limited"})])
    with pytest.raises(ValueError, match="expected a JSON array"):
        sources.fetch_remoteok(session)


def test_arbeitnow_follows_next_until_missing_and_pauses_between_pages():
    session = FakeSession(
        [
            FakeResponse(load_fixture("arbeitnow_page1.json")),
            FakeResponse(load_fixture("arbeitnow_page2.json")),
        ]
    )
    pauses: list[float] = []

    jobs = sources.fetch_arbeitnow(session, sleep=pauses.append)

    assert [c["params"] for c in session.calls] == [{"page": 1}, {"page": 2}]
    assert pauses == [1.0]  # one pause, before page 2 only
    # 4 items, one slug repeated across pages: dedup happens in the loader
    assert len(jobs) == 4
    assert jobs[0].source_job_id == "data-engineer-m-w-d-remote-datenwerk-gmbh-berlin-412233"
    assert all(j.source == "arbeitnow" for j in jobs)


def test_arbeitnow_stops_at_max_pages():
    page = load_fixture("arbeitnow_page1.json")  # always has a `next` link
    session = FakeSession([FakeResponse(page) for _ in range(10)])

    sources.fetch_arbeitnow(session, max_pages=3, sleep=lambda _: None)

    assert len(session.calls) == 3


def test_http_errors_are_raised():
    session = FakeSession([FakeResponse({}, status=503)])
    with pytest.raises(Exception, match="503"):
        sources.fetch_remoteok(session)


def test_session_retries_on_rate_limit_and_server_errors():
    session = sources.build_session()
    retry = session.get_adapter("https://remoteok.com").max_retries

    assert {429, 500, 502, 503, 504} <= set(retry.status_forcelist)
    assert retry.backoff_factor > 0
    assert session.headers["User-Agent"].startswith("remote-de-jobs-radar/")


def test_fetch_unknown_source():
    with pytest.raises(ValueError, match="Unknown source"):
        sources.fetch("remotive", session=FakeSession([]))
