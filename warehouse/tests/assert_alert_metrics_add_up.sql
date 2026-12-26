-- Every aggregate classifies each transaction once, and the same alerts give the same figures.
with cells as (
    select 'thresholds' as source, period, transactions,
        true_positives + false_positives + false_negatives + true_negatives as classified
    from {{ ref('agg_thresholds') }}
    union all
    select 'capacities', period, transactions,
        true_positives + false_positives + false_negatives + true_negatives
    from {{ ref('agg_capacities') }}
),

expected as (
    select period, count(*) as n, count(*) filter (where is_alert) as alerts
    from {{ ref('fct_scores') }}
    group by period
),

weeks as (
    select period, sum(transactions) as n, sum(alerts) as alerts
    from {{ ref('agg_model_weeks') }}
    group by period
)

select c.source, c.period
from cells as c
inner join expected as e using (period)
where c.transactions <> e.n or c.classified <> e.n
union all
select 'weeks', w.period
from weeks as w
inner join expected as e using (period)
where w.n <> e.n or w.alerts <> e.alerts
union all
select 'default capacity', c.period
from {{ ref('agg_capacities') }} as c
inner join expected as e using (period)
where c.daily_capacity = {{ var('daily_capacity') }} and c.alerts <> e.alerts
