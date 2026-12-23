-- Only the indexes that proved useful: docs/reports/query_performance.md
{{
    config(
        indexes=[
            {'columns': ['entity_key', 'event_second']},
            {'columns': ['day_number', 'amount']},
        ],
        post_hook="create index on {{ this }} (amount) where is_fraud",
    )
}}

select
    t.transaction_id,
    t.split,
    t.day_number,
    t.hour_of_day,
    t.event_second,
    t.entity_key,
    t.card_id,
    t.product_code,
    t.card_network || ' / ' || t.card_type as card_key,
    t.device_type || ' / ' || t.os_family || ' / ' || t.browser_family as device_key,
    t.purchaser_email_domain,
    t.recipient_email_domain,
    t.has_identity,
    t.amount,
    t.is_fraud,
    r.rule_high_amount,
    r.rule_velocity,
    r.rule_new_client,
    r.rule_missing_address,
    r.rule_high_amount or r.rule_velocity or r.rule_new_client
        or r.rule_missing_address as is_suspicious
from {{ ref('int_transactions') }} as t
inner join {{ ref('int_transaction_rules') }} as r using (transaction_id)
