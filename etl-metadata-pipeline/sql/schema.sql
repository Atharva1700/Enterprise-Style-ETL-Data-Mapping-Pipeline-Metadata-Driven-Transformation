-- Target schema for the metadata-driven ETL pipeline.
-- Mirrors the "target" section of config/mapping_metadata.yaml.

DROP TABLE IF EXISTS dim_customers;

CREATE TABLE dim_customers (
    customer_id      TEXT PRIMARY KEY,
    full_name        TEXT NOT NULL,
    email            TEXT NOT NULL,
    signup_date       DATE,
    annual_revenue   NUMERIC(14,2) DEFAULT 0,
    country_code     CHAR(3) DEFAULT 'UNK',
    account_status    TEXT DEFAULT 'UNKNOWN',
    loaded_at         TIMESTAMP NOT NULL DEFAULT now(),
    etl_run_id        TEXT NOT NULL
);

CREATE INDEX idx_dim_customers_country ON dim_customers (country_code);
CREATE INDEX idx_dim_customers_status  ON dim_customers (account_status);

-- Optional companion table to persist lineage inside the database too
-- (the engine also writes a flat lineage_output/lineage_log.jsonl file).
CREATE TABLE IF NOT EXISTS etl_lineage_log (
    id                 BIGSERIAL PRIMARY KEY,
    run_id             TEXT NOT NULL,
    row_number         INTEGER NOT NULL,
    rule_id            TEXT NOT NULL,
    source_field       TEXT,
    target_field       TEXT NOT NULL,
    transform          TEXT,
    source_value       TEXT,
    output_value       TEXT,
    validation_status  TEXT,
    validation_type    TEXT,
    logged_at          TIMESTAMP NOT NULL DEFAULT now()
);
