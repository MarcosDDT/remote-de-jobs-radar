"""Send new high-scoring postings from marts.fct_de_jobs to Telegram.

Delivery is at-least-once: each job is recorded in ops.notified_jobs (and
committed) right after its message is sent, so an Airflow retry skips what was
already delivered. Only a crash between the two steps can repeat one message.

Without TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID the notifier runs in dry-run
mode: messages are only logged and nothing is marked as notified.
"""

from __future__ import annotations

import html
import logging
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

import requests

log = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org"
SOURCE_NAMES = {"remoteok": "RemoteOK", "arbeitnow": "Arbeitnow"}

SELECT_SQL = """
SELECT f.job_key, f.source, f.title, f.company, f.location, f.url,
       f.salary_min, f.salary_max, f.posted_at, f.match_score, f.matched_labels
FROM marts.fct_de_jobs AS f
WHERE f.match_score >= %s
  AND f.posted_at >= now() - %s * interval '1 day'
  AND NOT EXISTS (SELECT 1 FROM ops.notified_jobs AS n WHERE n.job_key = f.job_key)
ORDER BY f.match_score DESC, f.posted_at DESC
LIMIT %s
"""

MARK_SQL = """
INSERT INTO ops.notified_jobs (job_key, notified_at) VALUES (%s, now())
ON CONFLICT (job_key) DO NOTHING
"""


# --------------------------------------------------------------------------- #
# Settings
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Settings:
    bot_token: str | None = None
    chat_id: str | None = None
    min_score: int = 60
    lookback_days: int = 3
    max_per_run: int = 15
    pause_s: float = 1.0

    @property
    def dry_run(self) -> bool:
        return not (self.bot_token and self.chat_id)

    @classmethod
    def from_env(cls) -> Settings:
        env = os.environ
        return cls(
            bot_token=env.get("TELEGRAM_BOT_TOKEN") or None,
            chat_id=env.get("TELEGRAM_CHAT_ID") or None,
            min_score=int(env.get("NOTIFY_MIN_SCORE", 60)),
            lookback_days=int(env.get("NOTIFY_LOOKBACK_DAYS", 3)),
            max_per_run=int(env.get("NOTIFY_MAX_PER_RUN", 15)),
        )


# --------------------------------------------------------------------------- #
# Message formatting
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Job:
    job_key: str
    source: str
    title: str | None
    company: str | None
    location: str | None
    url: str
    salary_min: Any
    salary_max: Any
    posted_at: datetime | None
    match_score: int
    matched_labels: list[str]


def _esc(value: Any) -> str:
    """Escape text for Telegram's HTML parse mode (<, >, & and quotes)."""
    return html.escape(str(value), quote=True)


def _salary(job: Job) -> str | None:
    lo, hi = job.salary_min, job.salary_max
    if lo and hi:
        return f"{int(lo):,} – {int(hi):,}"
    if lo or hi:
        return f"{int(lo or hi):,}"
    return None


def format_message(job: Job) -> str:
    source = SOURCE_NAMES.get(job.source, job.source)
    lines = [f"<b>{_esc(job.title or 'Untitled role')}</b>"]
    lines.append(f"🏢 {_esc(job.company or 'Unknown company')}")
    if job.location:
        lines.append(f"📍 {_esc(job.location)}")
    if salary := _salary(job):
        lines.append(f"💰 {_esc(salary)}")
    labels = ", ".join(job.matched_labels or [])
    lines.append(f"⭐ Score {job.match_score}" + (f" · {_esc(labels)}" if labels else ""))
    if job.posted_at:
        lines.append(f"🗓 Posted {job.posted_at:%Y-%m-%d}")
    # Link to the posting on the source site (required by RemoteOK's terms).
    lines.append(f'<a href="{_esc(job.url)}">View on {_esc(source)}</a>')
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Telegram client
# --------------------------------------------------------------------------- #


class Sender(Protocol):
    def send(self, text: str) -> None: ...


class TelegramError(RuntimeError):
    pass


class TelegramClient:
    """Minimal Bot API client. Never logs or raises the token-bearing URL."""

    def __init__(self, token: str, chat_id: str, session: requests.Session | None = None):
        self._url = f"{TELEGRAM_API}/bot{token}/sendMessage"
        self._chat_id = chat_id
        self._session = session or requests.Session()

    def send(self, text: str, max_attempts: int = 3) -> None:
        payload = {
            "chat_id": self._chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        for attempt in range(1, max_attempts + 1):
            try:
                resp = self._session.post(self._url, json=payload, timeout=20)
            except requests.RequestException as exc:
                # The exception message contains the URL (and token): drop it.
                raise TelegramError(
                    f"network error talking to Telegram: {type(exc).__name__}"
                ) from None
            if resp.status_code == 429 and attempt < max_attempts:
                # Rate limited: the message was NOT delivered, so retrying is safe.
                retry_after = resp.json().get("parameters", {}).get("retry_after", 5)
                log.warning("Telegram rate limit, sleeping %ss", retry_after)
                time.sleep(retry_after)
                continue
            body = resp.json() if resp.content else {}
            if resp.status_code != 200 or not body.get("ok"):
                raise TelegramError(
                    f"Telegram API error {resp.status_code}: {body.get('description', 'unknown')}"
                )
            return


def discover_chat_ids(token: str) -> list[tuple[str, str]]:
    """(chat_id, name) of chats that recently messaged the bot (setup helper)."""
    try:
        resp = requests.get(f"{TELEGRAM_API}/bot{token}/getUpdates", timeout=20)
    except requests.RequestException as exc:
        raise TelegramError(f"network error talking to Telegram: {type(exc).__name__}") from None
    body = resp.json()
    if not body.get("ok"):
        raise TelegramError(f"Telegram API error: {body.get('description', 'unknown')}")
    chats: dict[str, str] = {}
    for update in body.get("result", []):
        chat = (update.get("message") or update.get("channel_post") or {}).get("chat")
        if chat:
            name = chat.get("username") or chat.get("title") or chat.get("first_name", "")
            chats[str(chat["id"])] = name
    return list(chats.items())


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #


def fetch_pending(conn: Any, settings: Settings) -> list[Job]:
    with conn.cursor() as cur:
        cur.execute(SELECT_SQL, (settings.min_score, settings.lookback_days, settings.max_per_run))
        rows = cur.fetchall()
    conn.commit()  # end the read transaction
    return [Job(*row) for row in rows]


def mark_notified(conn: Any, job_key: str) -> None:
    with conn.cursor() as cur:
        cur.execute(MARK_SQL, (job_key,))
    conn.commit()


def notify(
    conn: Any,
    settings: Settings | None = None,
    sender: Sender | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Send pending postings; returns how many were sent (or would be, in dry-run)."""
    settings = settings or Settings.from_env()
    if sender is None and not settings.dry_run:
        sender = TelegramClient(settings.bot_token, settings.chat_id)  # type: ignore[arg-type]

    jobs = fetch_pending(conn, settings)
    mode = "DRY-RUN" if sender is None else "live"
    log.info(
        "%d postings to notify (%s; score >= %d, last %d days, max %d)",
        len(jobs),
        mode,
        settings.min_score,
        settings.lookback_days,
        settings.max_per_run,
    )

    for i, job in enumerate(jobs):
        text = format_message(job)
        if sender is None:
            log.info("[dry-run] would send %s:\n%s", job.job_key, text)
            continue
        if i:
            sleep(settings.pause_s)  # stay well under Telegram's rate limits
        sender.send(text)
        mark_notified(conn, job.job_key)  # right after sending: retries won't duplicate
        log.info("sent %s", job.job_key)
    return len(jobs)
