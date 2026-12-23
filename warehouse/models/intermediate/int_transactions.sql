-- One row per transaction with its device, relative time and approximate customer.
select
    t.*,
    t.event_second / 86400 as day_number,
    t.event_second / 604800 as week_number,
    t.event_second / 3600 % 24 as hour_of_day,
    i.transaction_id is not null as has_identity,
    coalesce(i.device_type, 'unknown') as device_type,
    coalesce(i.os_family, 'unknown') as os_family,
    coalesce(i.browser_family, 'unknown') as browser_family,
    -- Same hypothesis as in the exploratory analysis: card, address and first day of the customer.
    t.card_id || '|' || coalesce(t.address_code::text, '?') || '|'
        || (t.event_second / 86400 - t.days_since_first) as entity_key
from {{ ref('stg_transactions') }} as t
left join {{ ref('stg_identities') }} as i using (transaction_id)
