# remote-de-jobs-radar

[![CI](https://github.com/MarcosDDT/remote-de-jobs-radar/actions/workflows/ci.yml/badge.svg)](https://github.com/MarcosDDT/remote-de-jobs-radar/actions/workflows/ci.yml)

An ELT pipeline that finds remote Data Engineering jobs, scores them against my
profile and sends the new matches to Telegram, twice a day.

**Stack:** Airflow 3.4 · dbt 1.11 · Postgres 16 · Python 3.12 · Docker Compose · GitHub Actions

## The problem

Remote Data Engineering roles are scattered across job boards and buried among
thousands of unrelated postings. In one early run, about 1,600 postings contained
15 data engineering roles, and only 2 of those were remote. Checking by hand is
slow, and good postings go stale quickly. This pipeline does the reading.

## Architecture

```mermaid
flowchart LR
    R[RemoteOK API] --> EL
    A[Arbeitnow API] --> EL
    subgraph Airflow["Airflow DAG · 09:00 and 18:00 Europe/Madrid"]
        EL["extract_load<br/>one mapped task per source"] --> D["dbt_build"] --> N["notify"]
    end
    EL -->|upsert JSON| RAW
    subgraph Postgres
        RAW[(raw)] --> STG[(staging)] --> INT[(intermediate)] --> M[(marts)]
        SEED[(match_keywords seed)] --> INT
        OPS[(ops.notified_jobs)]
    end
    D -.->|builds and tests| STG
    M --> N
    N <-->|already sent?| OPS
    N --> T[Telegram]
```

## Data model

| Relation | Grain | Purpose |
|---|---|---|
| `raw.job_postings` | source + posting id | Untouched API payload (`jsonb`), first and last seen |
| `staging.stg_<source>__jobs` | posting | One view per source, cleaned into a common schema |
| `intermediate.int_jobs__scored` | posting | All sources combined and scored |
| `marts.fct_de_jobs` | posting | Remote target roles, with `match_score` and `matched_labels` |
| `marts.agg_skill_demand_weekly` | week + skill | Share of data engineering postings that mention each skill |
| `ops.notified_jobs` | posting | Alerts already sent |

## Run it

You need Docker with Compose v2, `make` and, for the local tests, Python 3.12.

```bash
git clone https://github.com/MarcosDDT/remote-de-jobs-radar.git
cd remote-de-jobs-radar
make init    # creates .env: set POSTGRES_PASSWORD (letters and digits only)
make up      # builds and starts Postgres and Airflow
```

Open <http://127.0.0.1:8080> and trigger `remote_de_jobs`. Both ports are
published on localhost only.

**Telegram is optional.** Without a token, alerts are only logged. To receive them:

1. Create a bot with [@BotFather](https://t.me/BotFather), set `TELEGRAM_BOT_TOKEN`
   in `.env` and send your bot `/start`.
2. Run `make venv`, then `make telegram-chat-id`, and set `TELEGRAM_CHAT_ID`.
3. Run `make up` again so Airflow picks up the new values.

Other useful commands (`make help` lists them all):

```bash
make venv test   # unit and integration tests
make dbt-build   # seed, run and test the dbt models
make psql        # query the results
```

## Design decisions

- **ELT with `jsonb`.** Payloads are stored exactly as received, so a new field or
  a parsing fix only needs a dbt change, for every posting already collected.
- **Idempotent loads.** An upsert on `(source, source_job_id)` makes task retries
  and manual re-runs safe.
- **Scoring rules in a seed.** [`match_keywords.csv`](dbt/seeds/match_keywords.csv)
  holds regex patterns and weights. Changing the target profile is a CSV edit.
- **dbt in its own virtualenv.** Airflow and dbt pin conflicting versions of shared
  libraries. Separate environments let each upgrade on its own.
- **Failure isolation.** Each source is its own mapped task, and dbt runs even if
  one fails. If dbt itself fails, no alerts go out.
- **At-least-once alerts.** Each posting is recorded right after its message is
  sent. A crash between the two can repeat one message, but never lose one.
- **Remote flag not taken at face value.** Arbeitnow's `remote` field misses postings
  that say "Remote" or "Homeoffice" in the title or location, so staging checks both.

## Continuous integration

Every push runs three jobs:

1. **Ruff + pytest**, including integration tests against a real Postgres.
2. **dbt build on fixtures**, then a check of the exact jobs and scores in the mart,
   because an empty table passes most dbt tests.
3. **DAG integrity** with Airflow installed from its official constraints file.

## Known limitations and roadmap

- [ ] A source that fails is easy to miss: the DAG run still ends green, and
      freshness is measured across all sources. Add per-source freshness and a
      failure alert.
- [ ] Add more job boards; the two current ones list few remote data roles.
- [ ] Detect the same job posted on several boards.
- [ ] Build a dashboard on `agg_skill_demand_weekly`.
- [ ] Run Airflow components separately. `standalone` without login is for local use only.

## Data sources

Job data comes from [Remote OK](https://remoteok.com) and
[Arbeitnow](https://www.arbeitnow.com). Every alert links to the original posting,
as Remote OK's API terms require.

## License

[MIT](LICENSE)
