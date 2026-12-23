select distinct
    device_type || ' / ' || os_family || ' / ' || browser_family as device_key,
    device_type,
    os_family,
    browser_family
from {{ ref('int_transactions') }}
