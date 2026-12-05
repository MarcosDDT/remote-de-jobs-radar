-- Publication dates in the future signal a parsing bug (e.g. ms vs s epochs).
-- One hour of tolerance absorbs clock skew between us and the source.
select job_key, posted_at
from {{ ref('int_jobs__scored') }}
where posted_at > now() + interval '1 hour'
