-- What would happen with each threshold of probability, in each period.
-- Each transaction is counted once, at the highest threshold it passes, and then accumulated.
with thresholds as (
    select percentage, percentage / 100.0::double precision as threshold
    from generate_series(1, 99) as t (percentage)
),

days as (
    select period, count(distinct day_number) as days
    from {{ ref('fct_scores') }}
    group by period
),

passed as (
    select
        period,
        width_bucket(
            probability, (select array_agg(threshold order by percentage) from thresholds)
        ) as percentage,
        {{ alert_counts('true') }}
    from {{ ref('fct_scores') }}
    group by 1, 2
),

accumulated as (
    select
        d.period,
        t.percentage,
        d.days,
        sum(p.transactions) as transactions,
        sum(p.frauds) as frauds,
        coalesce(sum(p.alerts) filter (where p.percentage >= t.percentage), 0) as alerts,
        coalesce(sum(p.true_positives) filter (where p.percentage >= t.percentage), 0)
            as true_positives,
        sum(p.fraud_amount) as fraud_amount,
        coalesce(sum(p.found_amount) filter (where p.percentage >= t.percentage), 0)
            as found_amount
    from days as d
    cross join thresholds as t
    inner join passed as p using (period)
    group by d.period, t.percentage, d.days
)

select
    period,
    (percentage / 100.0)::numeric(4, 2) as threshold,
    {{ alert_metrics('days') }}
from accumulated
