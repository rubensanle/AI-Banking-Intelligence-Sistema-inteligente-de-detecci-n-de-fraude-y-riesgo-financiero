-- What would happen reviewing a fixed number of transactions each day.
with counted as (
    select
        period,
        daily_capacity,
        count(distinct day_number) as days,
        {{ alert_counts('daily_rank <= daily_capacity') }}
    from {{ ref('fct_scores') }}
    cross join (values (25), (50), (75), (100), (150), (200), (300), (400)) as c (daily_capacity)
    group by period, daily_capacity
)

select
    period,
    daily_capacity::integer as daily_capacity,
    {{ alert_metrics('days') }}
from counted
