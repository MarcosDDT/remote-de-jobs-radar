# remote-de-jobs-radar

ELT pipeline that collects remote Data Engineering job postings from public APIs,
models them with dbt, scores them against a candidate profile and sends new matches
to Telegram.

> Work in progress. Full documentation arrives with the final phase.

## Quick start (current state)

```bash
make init   # creates .env from .env.example
make up     # starts Postgres 16 on 127.0.0.1:5433
make psql   # opens a psql shell on the `jobs` database
```
