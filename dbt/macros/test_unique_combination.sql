{#
    Generic test: the given columns are unique together.
    (Same idea as dbt_utils.unique_combination_of_columns, without the package.)
#}
{% test unique_combination_of_columns(model, columns) %}
    select {{ columns | join(', ') }}, count(*) as n
    from {{ model }}
    group by {{ columns | join(', ') }}
    having count(*) > 1
{% endtest %}
