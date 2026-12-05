-- A posting's salary range must not be inverted. Returns offending rows.
select job_key, salary_min, salary_max
from {{ ref('int_jobs__scored') }}
where salary_min is not null
  and salary_max is not null
  and salary_min > salary_max
