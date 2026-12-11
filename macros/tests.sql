{# Generic tests written here so the project needs no packages from the internet. #}

{# Fails on every row where the expression is false. Rows where it is null pass. #}
{% test expression_is_true(model, expression) %}
select * from {{ model }} where not ({{ expression }})
{% endtest %}

{# Fails on every combination of the columns that appears more than once. #}
{% test unique_combination(model, columns) %}
select {{ columns | join(', ') }}, count(*) as n
from {{ model }}
group by {{ columns | join(', ') }}
having count(*) > 1
{% endtest %}
