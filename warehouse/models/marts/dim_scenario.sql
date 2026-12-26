select
    scenario,
    case scenario
        when 'base' then 'Base'
        when 'expensive_review' then 'Revisión cara'
        when 'high_friction' then 'Fricción alta'
        when 'partial_recovery' then 'Recuperación parcial'
        else scenario
    end as scenario_name,
    review_cost,
    false_alarm_cost,
    fraud_fee,
    recovered_share
from {{ source('raw', 'scenarios') }}
