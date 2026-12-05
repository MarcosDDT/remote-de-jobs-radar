{#
    dbt's default concatenates schemas: <target.schema>_<custom_schema>
    (e.g. analytics_staging). In this single-environment project we want the
    custom schema name as-is: staging, intermediate, marts, seeds.
#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- else -%}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}
