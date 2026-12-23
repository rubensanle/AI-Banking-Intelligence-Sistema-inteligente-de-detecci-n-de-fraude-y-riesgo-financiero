-- Long format: a new segment adds rows, not columns. Only labelled transactions.
{% set segments = {
    'product': 'f.product_code',
    'card type': 'c.card_type',
    'card network': 'c.card_network',
    'device type': 'd.device_type',
    'operating system': 'd.os_family',
    'purchaser email provider': 'e.provider',
    'hour of day': "lpad(f.hour_of_day::text, 2, '0')",
} %}

with labelled as (
    select
        f.amount,
        f.is_fraud,
        {% for name, expression in segments.items() %}
        {{ expression }} as segment_{{ loop.index }}{{ ',' if not loop.last }}
        {% endfor %}
    from {{ ref('fct_transactions') }} as f
    inner join {{ ref('dim_card') }} as c using (card_key)
    inner join {{ ref('dim_device') }} as d using (device_key)
    inner join {{ ref('dim_email_domain') }} as e on e.email_domain = f.purchaser_email_domain
    where f.is_fraud is not null
),

overall as (
    select avg(is_fraud::integer) as fraud_rate from labelled
),

segments as (
    {% for name in segments %}
    select '{{ name }}' as segment, segment_{{ loop.index }} as category, {{ fraud_metrics() }}
    from labelled
    group by segment_{{ loop.index }}
    {{ 'union all' if not loop.last }}
    {% endfor %}
)

select
    s.*,
    round(s.fraud_rate / nullif(o.fraud_rate, 0), 3)::numeric(8, 3) as lift
from segments as s
cross join overall as o
