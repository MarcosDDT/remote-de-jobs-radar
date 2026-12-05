from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
import requests

from jobs_tracker.notify import (
    Job,
    Settings,
    TelegramClient,
    TelegramError,
    format_message,
    notify,
)

NOW = datetime.now(UTC)


def make_job(**overrides) -> Job:
    base = dict(
        job_key="remoteok:1",
        source="remoteok",
        title="Senior Data Engineer",
        company="Northwind",
        location="Worldwide",
        url="https://remoteok.com/remote-jobs/1",
        salary_min=Decimal("90000"),
        salary_max=Decimal("130000"),
        posted_at=NOW,
        match_score=90,
        matched_labels=["airflow", "data engineer"],
    )
    return Job(**{**base, **overrides})


# ----------------------------- formatting ---------------------------------- #


def test_format_message_escapes_html_from_the_api():
    job = make_job(
        title="Data Engineer <Python & SQL>",
        company='"Acme" & Co',
        url="https://example.com/job?a=1&b=2",
    )

    text = format_message(job)

    assert "<b>Data Engineer &lt;Python &amp; SQL&gt;</b>" in text
    assert "&quot;Acme&quot; &amp; Co" in text
    assert 'href="https://example.com/job?a=1&amp;b=2"' in text
    assert "<Python" not in text  # would break Telegram's HTML parser


def test_format_message_links_back_to_source_with_salary_and_labels():
    text = format_message(make_job())

    assert '<a href="https://remoteok.com/remote-jobs/1">View on RemoteOK</a>' in text
    assert "90,000 – 130,000" in text
    assert "Score 90 · airflow, data engineer" in text


def test_format_message_without_optional_fields():
    text = format_message(
        make_job(source="arbeitnow", location=None, salary_min=None, salary_max=None)
    )

    assert "📍" not in text
    assert "💰" not in text
    assert "View on Arbeitnow" in text


def test_settings_dry_run_without_credentials():
    assert Settings().dry_run
    assert Settings(bot_token="t").dry_run
    assert not Settings(bot_token="t", chat_id="1").dry_run


# ----------------------------- Telegram client ----------------------------- #


class FakeResp:
    def __init__(self, status: int, body: dict):
        self.status_code = status
        self._body = body
        self.content = b"x"

    def json(self):
        return self._body


class FakePostSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.posts = []

    def post(self, url, json, timeout):
        self.posts.append(json)
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def test_client_retries_after_rate_limit(monkeypatch):
    monkeypatch.setattr("jobs_tracker.notify.time.sleep", lambda s: None)
    session = FakePostSession(
        [
            FakeResp(429, {"ok": False, "parameters": {"retry_after": 1}}),
            FakeResp(200, {"ok": True}),
        ]
    )

    TelegramClient("SECRET", "42", session=session).send("hi")

    assert len(session.posts) == 2
    assert session.posts[0] == {
        "chat_id": "42",
        "text": "hi",
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }


def test_client_errors_never_leak_the_token():
    url = "https://api.telegram.org/botSECRET/sendMessage"
    session = FakePostSession([requests.ConnectionError(f"Max retries exceeded with url: {url}")])

    with pytest.raises(TelegramError) as exc_info:
        TelegramClient("SECRET", "42", session=session).send("hi")

    assert "SECRET" not in str(exc_info.value)
    assert exc_info.value.__cause__ is None  # original exception (with URL) not chained


def test_client_raises_on_api_error():
    session = FakePostSession([FakeResp(400, {"ok": False, "description": "chat not found"})])
    with pytest.raises(TelegramError, match="chat not found"):
        TelegramClient("SECRET", "42", session=session).send("hi")


# ------------------------ integration (Postgres) --------------------------- #


class FakeSender:
    def __init__(self, fail_on: int | None = None):
        self.sent: list[str] = []
        self.fail_on = fail_on

    def send(self, text: str) -> None:
        if self.fail_on is not None and len(self.sent) == self.fail_on:
            raise TelegramError("boom")
        self.sent.append(text)


LIVE = Settings(bot_token="t", chat_id="1")


@pytest.fixture
def fct(pg_conn):
    """A minimal marts.fct_de_jobs with one row per selection rule."""
    pg_conn.execute("CREATE SCHEMA IF NOT EXISTS marts")
    pg_conn.execute("DROP TABLE IF EXISTS marts.fct_de_jobs")
    pg_conn.execute(
        """
        CREATE TABLE marts.fct_de_jobs (
            job_key text, source text, title text, company text, location text,
            url text, salary_min numeric, salary_max numeric, posted_at timestamptz,
            match_score integer, matched_labels text[]
        )
        """
    )
    rows = [
        ("remoteok:top", 90, NOW - timedelta(hours=2)),  # sent first (best score)
        ("remoteok:old", 95, NOW - timedelta(days=10)),  # outside the lookback window
        ("remoteok:low", 40, NOW),  # below min score
        ("remoteok:done", 70, NOW),  # already notified
        ("arbeitnow:ok", 65, NOW - timedelta(days=1)),  # sent second
    ]
    for key, score, posted in rows:
        pg_conn.execute(
            "INSERT INTO marts.fct_de_jobs VALUES "
            "(%s, %s, 'Data Engineer', 'Acme', 'Remote', 'https://x.test/' || %s, "
            "NULL, NULL, %s, %s, ARRAY['data engineer'])",
            (key, key.split(":")[0], key, posted, score),
        )
    pg_conn.execute("INSERT INTO ops.notified_jobs (job_key) VALUES ('remoteok:done')")
    pg_conn.commit()
    return pg_conn


def notified(conn) -> set[str]:
    return {r[0] for r in conn.execute("SELECT job_key FROM ops.notified_jobs").fetchall()}


@pytest.mark.integration
def test_sends_only_new_recent_high_scores_and_marks_them(fct):
    sender, pauses = FakeSender(), []

    assert notify(fct, LIVE, sender=sender, sleep=pauses.append) == 2

    assert ["remoteok:top" in sender.sent[0], "arbeitnow:ok" in sender.sent[1]] == [True, True]
    assert notified(fct) == {"remoteok:done", "remoteok:top", "arbeitnow:ok"}
    assert pauses == [1.0]  # one pause between the two messages


@pytest.mark.integration
def test_second_run_sends_nothing(fct):
    notify(fct, LIVE, sender=FakeSender(), sleep=lambda _: None)
    sender = FakeSender()

    assert notify(fct, LIVE, sender=sender, sleep=lambda _: None) == 0
    assert sender.sent == []


@pytest.mark.integration
def test_failure_midway_keeps_already_sent_jobs_marked(fct):
    with pytest.raises(TelegramError):
        notify(fct, LIVE, sender=FakeSender(fail_on=1), sleep=lambda _: None)

    # first message went out and was recorded; a retry will only send the second
    assert notified(fct) == {"remoteok:done", "remoteok:top"}
    retry = FakeSender()
    notify(fct, LIVE, sender=retry, sleep=lambda _: None)
    assert len(retry.sent) == 1 and "arbeitnow:ok" in retry.sent[0]


@pytest.mark.integration
def test_respects_max_per_run(fct):
    sender = FakeSender()
    settings = Settings(bot_token="t", chat_id="1", max_per_run=1)

    assert notify(fct, settings, sender=sender, sleep=lambda _: None) == 1
    assert "remoteok:top" in sender.sent[0]


@pytest.mark.integration
def test_dry_run_marks_nothing(fct):
    assert notify(fct, Settings()) == 2  # no token: log only
    assert notified(fct) == {"remoteok:done"}
