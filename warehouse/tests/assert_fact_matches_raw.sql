-- No transaction may be lost, duplicated or altered between the first layer and the last one.
with origin as (
    select split, count(*) as n, sum(transaction_amt) as amount, sum(is_fraud) as frauds
    from {{ source('raw', 'transactions') }}
    group by split
),

fact as (
    select split, count(*) as n, sum(amount) as amount, sum(is_fraud::integer) as frauds
    from {{ ref('fct_transactions') }}
    group by split
)

(select * from origin except select * from fact)
union all
(select * from fact except select * from origin)
