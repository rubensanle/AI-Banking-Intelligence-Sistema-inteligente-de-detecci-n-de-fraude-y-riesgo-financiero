-- Alert rules an analyst could apply by hand. They only use the transaction and earlier ones.
with history as (
    select
        *,
        count(*) over (
            partition by entity_key
            order by event_second
            -- "1 preceding" leaves out the same second: its order is unknown.
            range between {{ var('velocity_window_seconds') }} preceding and 1 preceding
        ) as previous_in_window
    from {{ ref('int_transactions') }}
)

select
    transaction_id,
    amount >= {{ var('high_amount') }} as rule_high_amount,
    entity_key is not null
        and previous_in_window >= {{ var('velocity_previous_transactions') }} as rule_velocity,
    coalesce(days_since_first = 0, false)
        and amount >= {{ var('new_client_high_amount') }} as rule_new_client,
    address_code is null as rule_missing_address
from history
