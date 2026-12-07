"""After `dbt build` on the fixtures: are the right jobs, with the right scores, in the mart?

dbt tests check properties (unique, not null, ...), and an empty table passes
all of them. This checks actual results.
"""

from __future__ import annotations

import sys

from jobs_tracker.db import connect

EXPECTED = {
    # data engineer 50 + airflow/dbt/redshift 30 + python/sql/aws 15 + worldwide 15
    "remoteok:1093001": 110,
    # analytics engineer 40 + dbt 10 + snowflake/sql 10 + europe 15
    "remoteok:1093002": 75,
    # data engineer 50 + airflow/dbt 20 + python/sql 10
    "arbeitnow:data-engineer-m-w-d-remote-datenwerk-gmbh-berlin-412233": 80,
    # analytics engineer 40 + dbt 10 + sql 5
    "arbeitnow:senior-analytics-engineer-remote-eu-cloudlytics-412235": 55,
}


def main() -> None:
    with connect() as conn:
        rows = conn.execute("SELECT job_key, match_score FROM marts.fct_de_jobs").fetchall()
    if (actual := dict(rows)) != EXPECTED:
        sys.exit(f"marts.fct_de_jobs mismatch\nexpected: {EXPECTED}\nactual:   {actual}")
    print(f"marts.fct_de_jobs OK ({len(actual)} jobs)")


if __name__ == "__main__":
    main()
