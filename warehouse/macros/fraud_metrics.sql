{# Shared by every aggregate, so that each metric has a single definition.
   Without labels the frauds are unknown, not zero. #}
{% macro fraud_metrics() -%}
    count(*)::integer as transactions,
    sum(amount)::numeric(15, 3) as amount,
    case when count(is_fraud) > 0 then count(*) filter (where is_fraud) end::integer as frauds,
    case
        when count(is_fraud) > 0 then coalesce(sum(amount) filter (where is_fraud), 0)
    end::numeric(15, 3) as fraud_amount,
    round(avg(is_fraud::integer), 6)::numeric(7, 6) as fraud_rate
{%- endmacro %}
