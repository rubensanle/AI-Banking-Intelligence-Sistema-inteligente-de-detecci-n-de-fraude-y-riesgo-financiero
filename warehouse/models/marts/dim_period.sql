-- Each period was judged by a model that had only seen earlier weeks.
with names (period, period_order, period_name, use) as (
    values
    ('period_2'::text, 1, 'Ajuste (1)'::text, 'Se usó para ajustar el modelo'::text),
    ('period_3', 2, 'Ajuste (2)', 'Se usó para ajustar el modelo'),
    ('validation', 3, 'Validación', 'Se usó para confirmar la elección'),
    ('test', 4, 'Prueba', 'No influyó en ninguna decisión')
),

days as (
    select
        p.period,
        min(t.day_number)::integer as first_day,
        max(t.day_number)::integer as last_day
    from {{ source('raw', 'predictions') }} as p
    inner join {{ ref('int_transactions') }} as t using (transaction_id)
    group by p.period
)

select
    n.period,
    n.period_order,
    n.period_name,
    n.use,
    d.first_day,
    d.last_day,
    round(m.pr_auc::numeric, 6)::numeric(7, 6) as pr_auc,
    round(m.pr_auc_low::numeric, 6)::numeric(7, 6) as pr_auc_low,
    round(m.pr_auc_high::numeric, 6)::numeric(7, 6) as pr_auc_high,
    round(m.roc_auc::numeric, 6)::numeric(7, 6) as roc_auc,
    round(m.brier::numeric, 6)::numeric(7, 6) as brier
from names as n
inner join days as d using (period)
inner join {{ source('raw', 'model_periods') }} as m using (period)
