-- Performance of each alert rule on the labelled transactions.
{% set rules = ['rule_high_amount', 'rule_velocity', 'rule_new_client', 'rule_missing_address', 'is_suspicious'] %}

with labelled as (
    select * from {{ ref('fct_transactions') }} where is_fraud is not null
),

totals as (
    select
        count(*) as transactions,
        count(*) filter (where is_fraud) as frauds,
        sum(amount) filter (where is_fraud) as fraud_amount
    from labelled
),

rules as (
    {% for rule in rules %}
    select
        '{{ 'any rule' if rule == 'is_suspicious' else rule | replace('rule_', '') | replace('_', ' ') }}' as rule,
        count(*) as alerts,
        count(*) filter (where is_fraud) as frauds_caught,
        coalesce(sum(amount) filter (where is_fraud), 0) as fraud_amount_caught
    from labelled
    where {{ rule }}
    {{ 'union all' if not loop.last }}
    {% endfor %}
)

select
    r.rule,
    r.alerts::integer as alerts,
    r.frauds_caught::integer as frauds_caught,
    r.fraud_amount_caught::numeric(15, 3) as fraud_amount_caught,
    round(r.alerts::numeric / t.transactions, 6)::numeric(7, 6) as alert_rate,
    round(r.frauds_caught::numeric / nullif(r.alerts, 0), 6)::numeric(7, 6) as "precision",
    round(r.frauds_caught::numeric / nullif(t.frauds, 0), 6)::numeric(7, 6) as recall,
    round(r.fraud_amount_caught / nullif(t.fraud_amount, 0), 6)::numeric(7, 6) as amount_recall
from rules as r
cross join totals as t
