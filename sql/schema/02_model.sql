-- Results of the final model, published by `bankguard publish`. Each publication replaces them.
CREATE TABLE IF NOT EXISTS raw.predictions (
    transaction_id  integer          PRIMARY KEY,
    period          text             NOT NULL
                    CHECK (period IN ('period_2', 'period_3', 'validation', 'test')),
    probability     double precision NOT NULL CHECK (probability BETWEEN 0 AND 1)
);

CREATE TABLE IF NOT EXISTS raw.reasons (
    transaction_id  integer          NOT NULL REFERENCES raw.predictions,
    position        smallint         NOT NULL CHECK (position > 0),
    feature         text             NOT NULL,
    value           text,
    contribution    double precision NOT NULL,
    PRIMARY KEY (transaction_id, position)
);

CREATE TABLE IF NOT EXISTS raw.features (
    feature         text             PRIMARY KEY,
    label           text             NOT NULL,
    description     text             NOT NULL,
    feature_group   text             NOT NULL,
    interpretable   boolean          NOT NULL,
    weight          double precision NOT NULL CHECK (weight BETWEEN 0 AND 1)
);

CREATE TABLE IF NOT EXISTS raw.model_periods (
    period          text             PRIMARY KEY,
    pr_auc          double precision NOT NULL,
    pr_auc_low      double precision NOT NULL,
    pr_auc_high     double precision NOT NULL,
    roc_auc         double precision NOT NULL,
    brier           double precision NOT NULL
);

CREATE TABLE IF NOT EXISTS raw.model_weeks (
    week_number     integer          PRIMARY KEY,
    pr_auc          double precision NOT NULL,
    psi             double precision NOT NULL CHECK (psi >= 0)
);

CREATE TABLE IF NOT EXISTS raw.scenarios (
    scenario         text           PRIMARY KEY,
    review_cost      numeric(10, 2) NOT NULL,
    false_alarm_cost numeric(10, 2) NOT NULL,
    fraud_fee        numeric(10, 2) NOT NULL,
    recovered_share  numeric(4, 3)  NOT NULL CHECK (recovered_share BETWEEN 0 AND 1)
);

CREATE TABLE IF NOT EXISTS raw.publications (
    publication_id  integer     GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    published_at    timestamptz NOT NULL DEFAULT now(),
    model_sha256    text        NOT NULL,
    predictions     integer     NOT NULL,
    reasons         integer     NOT NULL
);

COMMENT ON TABLE raw.predictions IS 'Probabilidad de cada operación, dada por un modelo que no la vio';
COMMENT ON TABLE raw.reasons IS 'Variables que más pesan en las operaciones de mayor riesgo';
COMMENT ON TABLE raw.features IS 'Variables del modelo y peso medio';
COMMENT ON TABLE raw.model_periods IS 'Métricas del modelo en cada periodo';
COMMENT ON TABLE raw.model_weeks IS 'Métricas del modelo en cada semana';
COMMENT ON TABLE raw.scenarios IS 'Costes supuestos: no proceden de los datos';
COMMENT ON TABLE raw.publications IS 'Registro de las publicaciones: cuándo y de qué modelo';
