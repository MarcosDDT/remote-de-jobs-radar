-- Arbeitnow postings mapped to the common staging schema.
with source as (

    select * from {{ source('raw', 'job_postings') }}
    where source = 'arbeitnow'

)

select
    'arbeitnow:' || source_job_id                             as job_key,
    source,
    source_job_id,
    nullif(trim(payload ->> 'title'), '')                     as title,
    nullif(trim(payload ->> 'company_name'), '')              as company,
    nullif(trim(payload ->> 'location'), '')                  as location,
    -- The API's `remote` flag misses many postings that say "Remote" or
    -- "Homeoffice" in the title/location, so either signal counts.
    coalesce((payload ->> 'remote')::boolean, false)
        or concat_ws(' ', payload ->> 'title', payload ->> 'location')
           ~* '\m(remote|homeoffice|home office|work from home)\M'
                                                              as is_remote,
    {{ jsonb_to_text_array("payload -> 'tags'") }}            as tags,
    payload ->> 'url'                                         as url,
    null::numeric                                             as salary_min,  -- not provided
    null::numeric                                             as salary_max,
    to_timestamp((payload ->> 'created_at')::bigint)          as posted_at,
    {{ strip_html("payload ->> 'description'") }}             as description_text,
    first_seen_at,
    last_seen_at
from source
