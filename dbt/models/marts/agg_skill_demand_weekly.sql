-- Which skills Data Engineering postings ask for, week by week.
--
-- Skills are the positive `text` rules of the match_keywords seed (airflow,
-- dbt, python, ...), not the sources' free-form tags, which are inconsistent
-- across boards. All target-role postings count (remote or not) to give a
-- wider view of market demand than the alert table.
with target_jobs as (

    select
        job_key,
        date_trunc('week', posted_at)::date   as week_start,
        matched_labels
    from {{ ref('int_jobs__scored') }}
    where is_target_role

),

skills as (

    select distinct label as skill
    from {{ ref('match_keywords') }}
    where match_on = 'text' and weight > 0

),

job_skills as (

    select target_jobs.week_start, target_jobs.job_key, skills.skill
    from target_jobs
    inner join skills on skills.skill = any(target_jobs.matched_labels)

),

weekly_totals as (

    select week_start, count(*) as jobs_in_week
    from target_jobs
    group by week_start

)

select
    job_skills.week_start,
    job_skills.skill,
    count(distinct job_skills.job_key)                                      as job_count,
    weekly_totals.jobs_in_week,
    round(count(distinct job_skills.job_key)::numeric / weekly_totals.jobs_in_week, 3)
                                                                            as share_of_jobs
from job_skills
inner join weekly_totals using (week_start)
group by job_skills.week_start, job_skills.skill, weekly_totals.jobs_in_week
