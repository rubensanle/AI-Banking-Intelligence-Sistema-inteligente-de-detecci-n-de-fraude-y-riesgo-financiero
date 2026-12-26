{# Shared by every table that measures alerts, so that each metric has a single definition.
   First count, then divide. `condition` says which transactions have an alert. #}
{% macro alert_counts(condition) -%}
    count(*) as transactions,
    count(*) filter (where is_fraud) as frauds,
    count(*) filter (where {{ condition }}) as alerts,
    count(*) filter (where {{ condition }} and is_fraud) as true_positives,
    sum(amount) filter (where is_fraud) as fraud_amount,
    coalesce(sum(amount) filter (where {{ condition }} and is_fraud), 0) as found_amount
{%- endmacro %}

{% macro alert_metrics(days) -%}
    transactions::integer as transactions,
    alerts::integer as alerts,
    true_positives::integer as true_positives,
    (alerts - true_positives)::integer as false_positives,
    (frauds - true_positives)::integer as false_negatives,
    (transactions - alerts - frauds + true_positives)::integer as true_negatives,
    round(alerts::numeric / {{ days }}, 1)::numeric(8, 1) as alerts_per_day,
    round(true_positives::numeric / nullif(alerts, 0), 6)::numeric(7, 6) as "precision",
    round(true_positives::numeric / nullif(frauds, 0), 6)::numeric(7, 6) as recall,
    round(
        (alerts - true_positives)::numeric / nullif(transactions - frauds, 0), 6
    )::numeric(7, 6) as false_positive_rate,
    round(found_amount / nullif(fraud_amount, 0), 6)::numeric(7, 6) as amount_recall
{%- endmacro %}
