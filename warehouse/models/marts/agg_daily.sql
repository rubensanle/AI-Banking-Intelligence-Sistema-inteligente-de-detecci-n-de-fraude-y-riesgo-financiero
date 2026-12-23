select
    f.day_number,
    d.week_number,
    f.split,
    {{ fraud_metrics() }},
    count(*) filter (where f.is_suspicious)::integer as suspicious
from {{ ref('fct_transactions') }} as f
inner join {{ ref('dim_day') }} as d using (day_number)
group by f.day_number, d.week_number, f.split
