-- All sources in one relation, scored against the rules in seeds/match_keywords.csv.
with jobs as (

    select * from {{ ref('stg_remoteok__jobs') }}
    union all
    select * from {{ ref('stg_arbeitnow__jobs') }}

),

keywords as (

    select * from {{ ref('match_keywords') }}

),

-- One row per (job, rule that matched). ~* is a case-insensitive regex match.
matches as (

    select
        jobs.job_key,
        keywords.match_on,
        keywords.weight,
        keywords.label
    from jobs
    inner join keywords
        on case keywords.match_on
            when 'title' then coalesce(jobs.title, '') ~* keywords.pattern
            when 'location' then coalesce(jobs.location, '') ~* keywords.pattern
            when 'text' then concat_ws(
                ' ', jobs.title, jobs.location, jobs.description_text,
                array_to_string(jobs.tags, ' ')
            ) ~* keywords.pattern
        end

),

scores as (

    select
        job_key,
        sum(weight)::integer                                    as match_score,
        array_agg(distinct label order by label)                as matched_labels,
        -- A target role is one whose title hits a positive title rule.
        bool_or(match_on = 'title' and weight > 0)              as is_target_role
    from matches
    group by job_key

)

select
    jobs.*,
    coalesce(scores.match_score, 0)                             as match_score,
    coalesce(scores.matched_labels, array[]::text[])            as matched_labels,
    coalesce(scores.is_target_role, false)                      as is_target_role
from jobs
left join scores using (job_key)
