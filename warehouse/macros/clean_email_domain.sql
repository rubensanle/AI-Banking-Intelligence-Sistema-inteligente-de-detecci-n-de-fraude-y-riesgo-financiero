{# "gmail" also appears without its extension. A missing domain is a category of its own. #}
{% macro clean_email_domain(column) -%}
    case lower(trim({{ column }}))
        when 'gmail' then 'gmail.com'
        else coalesce(lower(trim({{ column }})), 'unknown')
    end
{%- endmacro %}
