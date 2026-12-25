-- Features of each transaction. Reads the relations `transactions` and `identities`.
--
-- Every window ends at "1 PRECEDING" over seconds: a transaction sees neither itself nor those of
-- its same second, whose order is unknown. Windows are bounded to 30 days, so that a feature means
-- the same at the beginning and at the end of the dataset. The label is never read.
CREATE OR REPLACE TEMP TABLE events AS
SELECT
    t.TransactionID AS id,
    t.TransactionDT AS s,
    -- Exact sums: floating-point ones depend on the order of the threads.
    t.TransactionAmt::DECIMAL(18, 3) AS amount,
    t.ProductCD AS product,
    t.card1 AS card,
    t.addr1 AS address,
    {entity} AS client,
    CASE lower(trim(t.P_emaildomain))
        WHEN 'gmail' THEN 'gmail.com' ELSE lower(trim(t.P_emaildomain))
    END AS purchaser_email,
    CASE lower(trim(t.R_emaildomain))
        WHEN 'gmail' THEN 'gmail.com' ELSE lower(trim(t.R_emaildomain))
    END AS recipient_email,
    -- Without model nor browser there is nothing that identifies a device.
    CASE WHEN coalesce(i.DeviceInfo, i.id_31) IS NOT NULL
        THEN concat_ws('|', coalesce(i.DeviceInfo, '?'), coalesce(i.id_30, '?'),
                       coalesce(i.id_31, '?'), coalesce(i.id_33, '?'))
    END AS device
FROM transactions AS t
LEFT JOIN identities AS i USING (TransactionID);

CREATE OR REPLACE TEMP TABLE client_history AS
SELECT
    id,
    count(*) OVER h1 AS client_count_1h,
    count(*) OVER d1 AS client_count_24h,
    count(*) OVER d7 AS client_count_7d,
    count(*) OVER d30 AS client_count_30d,
    coalesce(sum(amount) OVER d1, 0)::DOUBLE AS client_amount_24h,
    (s - max(s) OVER d30) / 3600 AS client_hours_since_previous,
    (sum(amount) OVER d30)::DOUBLE / nullif(count(*) OVER d30, 0) AS client_amount_mean_30d,
    (max(amount) OVER d30)::DOUBLE AS client_amount_max_30d,
    (sum(amount * amount) OVER d30)::DOUBLE / nullif(count(*) OVER d30, 0) AS mean_square,
    count(*) OVER same_amount AS client_same_amount_30d,
    count(*) OVER same_product AS same_product,
    CASE WHEN count(purchaser_email) OVER d30 > 0 AND purchaser_email IS NOT NULL
        THEN (count(*) OVER same_email = 0)::INT
    END AS client_new_email
FROM events
WHERE client IS NOT NULL
WINDOW
    h1 AS (PARTITION BY client ORDER BY s RANGE BETWEEN 3600 PRECEDING AND 1 PRECEDING),
    d1 AS (PARTITION BY client ORDER BY s RANGE BETWEEN 86400 PRECEDING AND 1 PRECEDING),
    d7 AS (PARTITION BY client ORDER BY s RANGE BETWEEN 604800 PRECEDING AND 1 PRECEDING),
    d30 AS (PARTITION BY client ORDER BY s RANGE BETWEEN 2592000 PRECEDING AND 1 PRECEDING),
    same_amount AS (
        PARTITION BY client, amount ORDER BY s RANGE BETWEEN 2592000 PRECEDING AND 1 PRECEDING
    ),
    same_product AS (
        PARTITION BY client, product ORDER BY s RANGE BETWEEN 2592000 PRECEDING AND 1 PRECEDING
    ),
    same_email AS (
        PARTITION BY client, purchaser_email
        ORDER BY s RANGE BETWEEN 2592000 PRECEDING AND 1 PRECEDING
    );

CREATE OR REPLACE TEMP TABLE card_history AS
SELECT
    id,
    count(*) OVER h1 AS card_count_1h,
    count(*) OVER d1 AS card_count_24h,
    count(DISTINCT client) OVER d1 AS card_clients_24h,
    (s - max(s) OVER d30) / 3600 AS card_hours_since_previous,
    amount::DOUBLE / ((sum(amount) OVER d30)::DOUBLE / nullif(count(*) OVER d30, 0))
        AS card_amount_ratio_30d,
    count(*) OVER d30 AS card_count,
    CASE WHEN count(address) OVER d30 > 0 AND address IS NOT NULL
        THEN (count(*) OVER same_address = 0)::INT
    END AS card_new_address
FROM events
WINDOW
    h1 AS (PARTITION BY card ORDER BY s RANGE BETWEEN 3600 PRECEDING AND 1 PRECEDING),
    d1 AS (PARTITION BY card ORDER BY s RANGE BETWEEN 86400 PRECEDING AND 1 PRECEDING),
    d30 AS (PARTITION BY card ORDER BY s RANGE BETWEEN 2592000 PRECEDING AND 1 PRECEDING),
    same_address AS (
        PARTITION BY card, address ORDER BY s RANGE BETWEEN 2592000 PRECEDING AND 1 PRECEDING
    );

CREATE OR REPLACE TEMP TABLE device_history AS
SELECT
    id,
    count(*) OVER d1 AS device_count_24h,
    count(DISTINCT card) OVER d1 AS device_cards_24h,
    count(*) OVER d30 AS device_count,
    -- Unknown, and not "new", when the client has no earlier transaction with a device.
    CASE WHEN count(*) OVER client_devices > 0 THEN (count(*) OVER client_device = 0)::INT END
        AS client_new_device
FROM events
WHERE device IS NOT NULL
WINDOW
    d1 AS (PARTITION BY device ORDER BY s RANGE BETWEEN 86400 PRECEDING AND 1 PRECEDING),
    d30 AS (PARTITION BY device ORDER BY s RANGE BETWEEN 2592000 PRECEDING AND 1 PRECEDING),
    client_devices AS (
        PARTITION BY client ORDER BY s RANGE BETWEEN 2592000 PRECEDING AND 1 PRECEDING
    ),
    client_device AS (
        PARTITION BY client, device ORDER BY s RANGE BETWEEN 2592000 PRECEDING AND 1 PRECEDING
    );

CREATE OR REPLACE TEMP TABLE population AS
SELECT
    id,
    nullif(count(*) OVER total, 0) AS total,
    count(*) OVER by_address AS address_count,
    count(*) OVER by_email AS email_count,
    (sum(amount) OVER by_product)::DOUBLE / nullif(count(*) OVER by_product, 0) AS product_mean
FROM events
WINDOW
    total AS (ORDER BY s RANGE BETWEEN 2592000 PRECEDING AND 1 PRECEDING),
    by_address AS (
        PARTITION BY address ORDER BY s RANGE BETWEEN 2592000 PRECEDING AND 1 PRECEDING
    ),
    by_email AS (
        PARTITION BY purchaser_email ORDER BY s RANGE BETWEEN 2592000 PRECEDING AND 1 PRECEDING
    ),
    by_product AS (
        PARTITION BY product ORDER BY s RANGE BETWEEN 2592000 PRECEDING AND 1 PRECEDING
    );

CREATE OR REPLACE TEMP TABLE engineered AS
SELECT
    e.id AS TransactionID,
    e.client,

    (e.amount - floor(e.amount))::DOUBLE AS amount_cents,
    (e.amount <> round(e.amount, 2))::INT AS amount_sub_cent,
    e.amount::DOUBLE / p.product_mean AS amount_product_ratio_30d,

    e.s // 3600 % 24 AS hour,
    sin(2 * pi() * (e.s % 86400) / 86400) AS hour_sin,
    cos(2 * pi() * (e.s % 86400) / 86400) AS hour_cos,
    e.s // 86400 % 7 AS weekday,

    c.client_count_1h,
    c.client_count_24h,
    c.client_count_7d,
    c.client_count_30d,
    c.client_amount_24h,
    c.client_hours_since_previous,
    c.client_amount_mean_30d,
    c.client_amount_max_30d,
    e.amount::DOUBLE / c.client_amount_mean_30d AS client_amount_ratio_30d,
    -- One dollar of tolerance: with identical earlier amounts the deviation is zero.
    CASE WHEN c.client_count_30d >= 2 THEN
        (e.amount::DOUBLE - c.client_amount_mean_30d)
        / (1 + sqrt(greatest(c.mean_square - c.client_amount_mean_30d ** 2, 0)))
    END AS client_amount_deviation_30d,
    c.client_same_amount_30d,
    CASE WHEN c.client_count_30d > 0 THEN (c.same_product = 0)::INT END AS client_new_product,
    d.client_new_device,
    c.client_new_email,

    k.card_count_1h,
    k.card_count_24h,
    k.card_clients_24h,
    k.card_hours_since_previous,
    k.card_amount_ratio_30d,
    k.card_new_address,

    d.device_count_24h,
    d.device_cards_24h,

    k.card_count / p.total AS card_share_30d,
    CASE WHEN e.address IS NOT NULL THEN p.address_count / p.total END AS address_share_30d,
    CASE WHEN e.purchaser_email IS NOT NULL THEN p.email_count / p.total END AS email_share_30d,
    d.device_count / p.total AS device_share_30d,

    e.purchaser_email,
    e.recipient_email,
    (e.purchaser_email = e.recipient_email)::INT AS emails_match
FROM events AS e
LEFT JOIN client_history AS c USING (id)
LEFT JOIN card_history AS k USING (id)
LEFT JOIN device_history AS d USING (id)
LEFT JOIN population AS p USING (id);
