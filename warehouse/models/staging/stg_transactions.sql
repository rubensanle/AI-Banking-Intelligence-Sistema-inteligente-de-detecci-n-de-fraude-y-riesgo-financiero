select
    transaction_id,
    split,
    is_fraud = 1 as is_fraud,
    transaction_dt as event_second,
    transaction_amt as amount,
    product_cd as product_code,
    card1 as card_id,
    coalesce(card4, 'unknown') as card_network,
    -- "debit or credit" does not tell which one it is.
    case when card6 in ('debit', 'credit', 'charge card') then card6 else 'unknown' end as card_type,
    addr1 as address_code,
    d1 as days_since_first,
    {{ clean_email_domain('p_emaildomain') }} as purchaser_email_domain,
    {{ clean_email_domain('r_emaildomain') }} as recipient_email_domain
from {{ source('raw', 'transactions') }}
