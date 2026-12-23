#!/bin/sh
# Runs only when the volume is created. Changing a password later requires recreating the volume.
set -eu

psql --set ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres <<'SQL'
\getenv etl_password ETL_PASSWORD
\getenv reader_password READER_PASSWORD

-- Loads and transforms. Owns the databases, but is not a superuser.
CREATE ROLE bankguard_etl LOGIN PASSWORD :'etl_password';

-- BI, API and assistant. dbt grants it SELECT on the marts and nothing else.
CREATE ROLE bankguard_reader LOGIN PASSWORD :'reader_password' CONNECTION LIMIT 20;
ALTER ROLE bankguard_reader SET default_transaction_read_only = on;
ALTER ROLE bankguard_reader SET statement_timeout = '15s';

CREATE DATABASE bankguard OWNER bankguard_etl;
CREATE DATABASE bankguard_test OWNER bankguard_etl;
REVOKE ALL ON DATABASE bankguard, bankguard_test FROM PUBLIC;
GRANT CONNECT ON DATABASE bankguard, bankguard_test TO bankguard_reader;
SQL
