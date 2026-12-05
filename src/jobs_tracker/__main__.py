"""CLI entry point: `python -m jobs_tracker <command>`."""

from __future__ import annotations

import argparse
import logging
import sys

from jobs_tracker.sources import EXTRACTORS


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="jobs-tracker")
    sub = parser.add_subparsers(dest="command", required=True)

    el = sub.add_parser("extract-load", help="fetch a source and upsert it into raw.job_postings")
    el.add_argument("--source", choices=sorted(EXTRACTORS), action="append", required=True)
    sub.add_parser("init-db", help="create schemas and tables (idempotent)")
    sub.add_parser("notify", help="send new matches from marts.fct_de_jobs to Telegram")
    sub.add_parser("telegram-chat-id", help="list chats that messaged your bot (setup helper)")
    sub.add_parser("telegram-test", help="send a test message to TELEGRAM_CHAT_ID")

    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )

    # Telegram setup helpers: no database needed.
    if args.command in {"telegram-chat-id", "telegram-test"}:
        _telegram_helper(args.command)
        return

    from jobs_tracker.db import connect

    with connect() as conn:
        if args.command == "init-db":
            from jobs_tracker.load import ensure_schema

            ensure_schema(conn)
        elif args.command == "notify":
            from jobs_tracker.notify import notify

            notify(conn)
        else:
            from jobs_tracker.pipeline import extract_load

            for source in args.source:
                extract_load(source, conn)


def _telegram_helper(command: str) -> None:
    from jobs_tracker.notify import Settings, TelegramClient, discover_chat_ids

    settings = Settings.from_env()
    if not settings.bot_token:
        sys.exit("TELEGRAM_BOT_TOKEN is not set (add it to .env)")

    if command == "telegram-chat-id":
        chats = discover_chat_ids(settings.bot_token)
        if not chats:
            sys.exit("No messages found: open your bot in Telegram, send it /start, then retry.")
        for chat_id, name in chats:
            print(f"chat_id={chat_id}  ({name})")
        return

    if not settings.chat_id:
        sys.exit("TELEGRAM_CHAT_ID is not set (run `make telegram-chat-id` first)")
    TelegramClient(settings.bot_token, settings.chat_id).send(
        "✅ <b>remote-de-jobs-radar</b> is connected. New matches will arrive here."
    )
    print("Test message sent.")


if __name__ == "__main__":
    main()
