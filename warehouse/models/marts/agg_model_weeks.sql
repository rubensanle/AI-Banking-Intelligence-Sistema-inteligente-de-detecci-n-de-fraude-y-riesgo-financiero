with counted as (
    select
        d.week_number,
        s.period,
        count(distinct s.day_number) as days,
        avg(s.probability) as mean_probability,
        {{ alert_counts('s.is_alert') }}
    from {{ ref('fct_scores') }} as s
    inner join {{ ref('dim_day') }} as d using (day_number)
    group by d.week_number, s.period
)

select
    c.week_number,
    c.period,
    {{ alert_metrics('c.days') }},
    round(c.mean_probability::numeric, 6)::numeric(7, 6) as mean_probability,
    round(c.frauds::numeric / c.transactions, 6)::numeric(7, 6) as fraud_rate,
    round(w.pr_auc::numeric, 6)::numeric(7, 6) as pr_auc,
    round(w.psi::numeric, 6)::numeric(8, 6) as psi
from counted as c
left join {{ source('raw', 'model_weeks') }} as w using (week_number)
