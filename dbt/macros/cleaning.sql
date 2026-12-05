{# Reusable cleaning expressions shared by the staging models. #}

{# jsonb array of strings -> lower-cased text[]; anything else -> empty array. #}
{% macro jsonb_to_text_array(expr) -%}
    case
        when jsonb_typeof({{ expr }}) = 'array' then array(
            select lower(trim(tag))
            from jsonb_array_elements_text({{ expr }}) as t(tag)
            where trim(tag) <> ''
        )
        else array[]::text[]
    end
{%- endmacro %}

{# APIs send salaries as numbers, numeric strings, '' or 0: keep only real values. #}
{% macro clean_salary(expr) -%}
    case
        when trim({{ expr }}) ~ '^[0-9]+(\.[0-9]+)?$' then nullif(trim({{ expr }})::numeric, 0)
    end
{%- endmacro %}

{# HTML -> plain text: drop tags, decode common entities, collapse whitespace. #}
{% macro strip_html(expr) -%}
    nullif(trim(regexp_replace(
        replace(replace(replace(replace(replace(replace(
            regexp_replace({{ expr }}, '<[^>]*>', ' ', 'g'),
            '&nbsp;', ' '), '&amp;', '&'), '&lt;', '<'), '&gt;', '>'), '&quot;', '"'), '&#39;', ''''),
        '\s+', ' ', 'g'
    )), '')
{%- endmacro %}
