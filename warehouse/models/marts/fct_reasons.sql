select
    r.transaction_id,
    r.position::integer as position,
    r.feature,
    f.label,
    f.feature_group,
    f.interpretable,
    r.value,
    round(r.contribution::numeric, 4)::numeric(8, 4) as contribution
from {{ source('raw', 'reasons') }} as r
inner join {{ source('raw', 'features') }} as f using (feature)
