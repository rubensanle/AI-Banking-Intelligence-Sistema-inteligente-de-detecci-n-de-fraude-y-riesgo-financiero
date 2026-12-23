-- Each aggregate must add up to the fact table.
with expected as (
    select count(*) as n, sum(amount) as amount, count(*) filter (where is_fraud) as frauds
    from {{ ref('fct_transactions') }}
    where is_fraud is not null
),

actual as (
    select 'daily' as source, sum(transactions) as n, sum(amount) as amount, sum(frauds) as frauds
    from {{ ref('agg_daily') }}
    where split = 'train'
    union all
    select segment, sum(transactions), sum(amount), sum(frauds)
    from {{ ref('agg_segments') }}
    group by segment
)

select a.*
from actual as a
cross join expected as e
where (a.n, a.amount, a.frauds) is distinct from (e.n, e.amount, e.frauds)
