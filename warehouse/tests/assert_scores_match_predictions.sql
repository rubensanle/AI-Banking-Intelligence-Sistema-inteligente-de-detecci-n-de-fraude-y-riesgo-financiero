-- No prediction may be lost between its publication and the marts, and every one has a label.
with origin as (
    select count(*) as n, sum(probability) as total from {{ source('raw', 'predictions') }}
),

fact as (
    select count(*) as n, sum(probability) as total
    from {{ ref('fct_scores') }}
    where is_fraud is not null
)

select *
from origin as o
cross join fact as f
where o.n <> f.n or abs(coalesce(o.total, 0) - coalesce(f.total, 0)) > 1e-6
