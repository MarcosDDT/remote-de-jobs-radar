-- Remote postings for target Data Engineering roles: what the alerts read from.
select
    job_key,
    source,
    source_job_id,
    title,
    company,
    location,
    tags,
    url,
    salary_min,
    salary_max,
    posted_at,
    first_seen_at,
    match_score,
    matched_labels
from {{ ref('int_jobs__scored') }}
where is_remote
  and is_target_role
