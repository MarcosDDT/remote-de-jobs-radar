-- RemoteOK postings mapped to the common staging schema.
with source as (

    select * from {{ source('raw', 'job_postings') }}
    where source = 'remoteok'

)

select
    'remoteok:' || source_job_id                              as job_key,
    source,
    source_job_id,
    nullif(trim(payload ->> 'position'), '')                  as title,
    nullif(trim(payload ->> 'company'), '')                   as company,
    nullif(trim(payload ->> 'location'), '')                  as location,
    true                                                      as is_remote,  -- remote-only board
    {{ jsonb_to_text_array("payload -> 'tags'") }}            as tags,
    payload ->> 'url'                                         as url,  -- RemoteOK ToS: link back here
    {{ clean_salary("payload ->> 'salary_min'") }}            as salary_min,
    {{ clean_salary("payload ->> 'salary_max'") }}            as salary_max,
    to_timestamp((payload ->> 'epoch')::bigint)               as posted_at,
    {{ strip_html("payload ->> 'description'") }}             as description_text,
    first_seen_at,
    last_seen_at
from source
