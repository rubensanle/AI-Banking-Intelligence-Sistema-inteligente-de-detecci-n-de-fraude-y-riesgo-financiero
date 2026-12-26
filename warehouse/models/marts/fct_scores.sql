-- Transactions with a prediction. The model orders them; a person decides.
{{ config(indexes=[{'columns': ['period', 'daily_rank']}]) }}

with reasons as (
    select
        transaction_id,
        string_agg(
            label || case when contribution > 0 then ' (sube)' else ' (baja)' end,
            '; ' order by position
        ) as main_reasons
    from {{ ref('fct_reasons') }}
    where position <= 3
    group by transaction_id
),

ranked as (
    select
        t.transaction_id,
        p.period,
        t.day_number,
        t.amount,
        t.is_fraud,
        p.probability,
        row_number() over (
            partition by t.day_number
            order by p.probability desc, t.event_second, t.transaction_id
        )::integer as daily_rank,
        max(t.day_number) over () as last_day
    from {{ source('raw', 'predictions') }} as p
    inner join {{ ref('fct_transactions') }} as t using (transaction_id)
)

select
    r.transaction_id,
    r.period,
    r.day_number,
    r.amount,
    r.is_fraud,
    r.probability,
    case
        when r.probability >= {{ var('critical_risk') }} then 'Crítico'
        when r.probability >= {{ var('high_risk') }} then 'Alto'
        when r.probability >= {{ var('medium_risk') }} then 'Medio'
        else 'Bajo'
    end as risk_level,
    r.daily_rank,
    r.daily_rank <= {{ var('daily_capacity') }} as is_alert,
    -- Simulated: nobody has reviewed anything. Older alerts are closed with the real label.
    case
        when r.period <> 'test' or r.daily_rank > {{ var('daily_capacity') }} then 'Sin revisión'
        when r.day_number = r.last_day then 'Pendiente'
        when r.day_number = r.last_day - 1 then 'En revisión'
        when r.is_fraud then 'Fraude confirmado'
        else 'Descartada'
    end as simulated_status,
    m.main_reasons
from ranked as r
left join reasons as m using (transaction_id)
