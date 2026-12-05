-- Idempotent: safe to run on every pipeline execution.

CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS ops;

-- Landing table: one row per posting per source, payload stored untouched.
CREATE TABLE IF NOT EXISTS raw.job_postings (
    source         text        NOT NULL,
    source_job_id  text        NOT NULL,
    payload        jsonb       NOT NULL,
    first_seen_at  timestamptz NOT NULL DEFAULT now(),
    last_seen_at   timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT job_postings_pk PRIMARY KEY (source, source_job_id)
);

-- Supports incremental reads / freshness checks in dbt.
CREATE INDEX IF NOT EXISTS job_postings_last_seen_idx ON raw.job_postings (last_seen_at);

-- Which postings were already sent to Telegram (job_key = '<source>:<id>').
CREATE TABLE IF NOT EXISTS ops.notified_jobs (
    job_key      text        PRIMARY KEY,
    notified_at  timestamptz NOT NULL DEFAULT now()
);
