"""CLI: `python -m jobs_tracker extract-load --source remoteok`."""

from __future__ import annotations

import argparse
import logging

from jobs_tracker.db import connect
from jobs_tracker.load import ensure_schema
from jobs_tracker.pipeline import extract_load
from jobs_tracker.sources import EXTRACTORS


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="jobs-tracker")
    sub = parser.add_subparsers(dest="command", required=True)

    el = sub.add_parser("extract-load", help="fetch a source and upsert it into raw.job_postings")
    el.add_argument("--source", choices=sorted(EXTRACTORS), action="append", required=True)

    sub.add_parser("init-db", help="create schemas and tables (idempotent)")

    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )

    with connect() as conn:
        if args.command == "init-db":
            ensure_schema(conn)
        else:
            for source in args.source:
                extract_load(source, conn)


if __name__ == "__main__":
    main()
