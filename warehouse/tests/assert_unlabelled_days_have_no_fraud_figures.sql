-- The test period has no labels: its frauds are unknown. A zero would read as "no fraud".
select *
from {{ ref('agg_daily') }}
where
    (split = 'test' and num_nonnulls(frauds, fraud_amount, fraud_rate) > 0)
    or (split = 'train' and num_nulls(frauds, fraud_amount, fraud_rate) > 0)
