select
    transaction_id,
    coalesce(devicetype, 'unknown') as device_type,
    case
        when id_30 is null then 'unknown'
        when id_30 ilike 'windows%' then 'windows'
        when id_30 ilike 'ios%' then 'ios'
        when id_30 ilike 'mac%' then 'macos'
        when id_30 ilike 'android%' then 'android'
        when id_30 ilike 'linux%' then 'linux'
        else 'other'
    end as os_family,
    -- The order matters: "samsung browser" and "chrome for android" mention several names.
    case
        when id_31 is null then 'unknown'
        when id_31 ilike '%edge%' then 'edge'
        when id_31 ilike '%samsung%' then 'samsung'
        when id_31 ilike '%opera%' then 'opera'
        when id_31 ilike '%firefox%' then 'firefox'
        when id_31 ilike '%chrome%' then 'chrome'
        when id_31 ilike '%safari%' then 'safari'
        when id_31 ilike 'ie %' then 'internet explorer'
        else 'other'
    end as browser_family
from {{ source('raw', 'identities') }}
