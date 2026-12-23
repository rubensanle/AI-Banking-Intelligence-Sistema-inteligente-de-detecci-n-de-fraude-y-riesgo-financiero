-- Landing area: business columns exactly as they arrive from the validated Parquet files.
-- Names keep those of the source in lower case. Cleaning belongs to the staging layer.
CREATE SCHEMA IF NOT EXISTS raw;

CREATE TABLE IF NOT EXISTS raw.transactions (
    transaction_id  integer        PRIMARY KEY,
    split           text           NOT NULL CHECK (split IN ('train', 'test')),
    is_fraud        smallint       CHECK (is_fraud IN (0, 1)),
    transaction_dt  integer        NOT NULL CHECK (transaction_dt > 0),
    transaction_amt numeric(12, 3) NOT NULL CHECK (transaction_amt > 0),
    product_cd      text           NOT NULL,
    card1           integer        NOT NULL,
    card4           text,
    card6           text,
    addr1           integer,
    d1              integer,
    p_emaildomain   text,
    r_emaildomain   text,
    -- The test split of Kaggle is published without labels.
    CONSTRAINT label_only_in_train CHECK ((split = 'train') = (is_fraud IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS raw.identities (
    transaction_id  integer PRIMARY KEY REFERENCES raw.transactions,
    devicetype      text,
    id_30           text,
    id_31           text
);

CREATE TABLE IF NOT EXISTS raw.loads (
    load_id         integer     GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    loaded_at       timestamptz NOT NULL DEFAULT now(),
    source_sha256   text        NOT NULL,
    transactions    integer     NOT NULL,
    identities      integer     NOT NULL
);

COMMENT ON SCHEMA raw IS 'Columnas de negocio tal como llegan del Parquet validado';
COMMENT ON TABLE raw.transactions IS 'Una fila por operación, de train y test';
COMMENT ON TABLE raw.identities IS 'Datos del dispositivo, disponibles en parte de las operaciones';
COMMENT ON TABLE raw.loads IS 'Registro de las cargas: cuándo, desde qué archivos y cuántas filas';
