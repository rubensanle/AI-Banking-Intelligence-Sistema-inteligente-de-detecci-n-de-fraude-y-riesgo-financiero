with domains as (
    select purchaser_email_domain as email_domain from {{ ref('stg_transactions') }}
    union
    select recipient_email_domain from {{ ref('stg_transactions') }}
)

select
    d.email_domain,
    coalesce(p.provider, 'other') as provider
from domains as d
left join {{ ref('email_providers') }} as p on p.domain = d.email_domain
