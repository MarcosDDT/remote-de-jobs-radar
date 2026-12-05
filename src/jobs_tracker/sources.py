"""HTTP extractors for public job APIs.

Each extractor returns the postings exactly as the API sent them (ELT: no
transformation here). Cleaning and modelling happen later in dbt.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

log = logging.getLogger(__name__)

USER_AGENT = "remote-de-jobs-radar/0.1 (+https://github.com/MarcosDDT/remote-de-jobs-radar)"
REQUEST_TIMEOUT = 30  # seconds

REMOTEOK_URL = "https://remoteok.com/api"
ARBEITNOW_URL = "https://www.arbeitnow.com/api/job-board-api"


@dataclass(frozen=True)
class RawJob:
    """One posting as received from a source, plus its natural key."""

    source: str
    source_job_id: str
    payload: dict[str, Any]


def build_session(total_retries: int = 4, backoff_factor: float = 1.0) -> requests.Session:
    """Session with a User-Agent and automatic retries on 429 / 5xx.

    Waits grow exponentially (backoff_factor * 2**n) and a Retry-After header,
    if the server sends one, is honoured.
    """
    retry = Retry(
        total=total_retries,
        backoff_factor=backoff_factor,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        respect_retry_after_header=True,
        raise_on_status=False,  # let raise_for_status() produce a clear HTTPError
    )
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
    session.mount("https://", HTTPAdapter(max_retries=retry))
    return session


def _get_json(session: requests.Session, url: str, **params: Any) -> Any:
    resp = session.get(url, params=params or None, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


def fetch_remoteok(session: requests.Session) -> list[RawJob]:
    """RemoteOK returns a JSON array whose first element is a legal notice."""
    data = _get_json(session, REMOTEOK_URL)
    if not isinstance(data, list):
        raise ValueError(f"RemoteOK: expected a JSON array, got {type(data).__name__}")

    jobs = [
        RawJob("remoteok", str(item["id"]), item)
        for item in data
        # Skips the {"last_updated", "legal"} notice and anything without an id.
        if isinstance(item, dict) and item.get("id") is not None
    ]
    log.info("remoteok: fetched %d postings", len(jobs))
    return jobs


def _arbeitnow_pages(
    session: requests.Session, max_pages: int, pause_s: float, sleep: Callable[[float], None]
) -> Iterator[dict[str, Any]]:
    for page in range(1, max_pages + 1):
        if page > 1:
            sleep(pause_s)  # be polite between page requests
        body = _get_json(session, ARBEITNOW_URL, page=page)
        yield body
        if not (body.get("links") or {}).get("next"):
            return


def fetch_arbeitnow(
    session: requests.Session,
    max_pages: int = 5,
    pause_s: float = 1.0,
    sleep: Callable[[float], None] = time.sleep,
) -> list[RawJob]:
    """Arbeitnow is paginated: follow `links.next` up to `max_pages` pages."""
    jobs: list[RawJob] = []
    for body in _arbeitnow_pages(session, max_pages, pause_s, sleep):
        jobs.extend(RawJob("arbeitnow", item["slug"], item) for item in body.get("data", []))
    log.info("arbeitnow: fetched %d postings", len(jobs))
    return jobs


EXTRACTORS: dict[str, Callable[[requests.Session], list[RawJob]]] = {
    "remoteok": fetch_remoteok,
    "arbeitnow": fetch_arbeitnow,
}


def fetch(source: str, session: requests.Session | None = None) -> list[RawJob]:
    """Fetch all postings for a source name (see EXTRACTORS)."""
    try:
        extractor = EXTRACTORS[source]
    except KeyError:
        raise ValueError(
            f"Unknown source {source!r}; expected one of {sorted(EXTRACTORS)}"
        ) from None
    return extractor(session or build_session())
