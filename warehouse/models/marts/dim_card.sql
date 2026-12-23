select distinct
    card_network || ' / ' || card_type as card_key,
    card_network,
    card_type
from {{ ref('stg_transactions') }}
