select
    feature,
    label,
    description,
    feature_group,
    interpretable,
    round(weight::numeric, 6)::numeric(7, 6) as weight
from {{ source('raw', 'features') }}
