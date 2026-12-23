-- ShipFast's operations database (the part we are allowed to read).
DROP SCHEMA IF EXISTS ops CASCADE;
CREATE SCHEMA ops;

CREATE TABLE ops.accounts (
    account_no    text PRIMARY KEY,
    account_name  text NOT NULL,
    billing_email text,
    city          text
);

CREATE TABLE ops.shipments (
    shipment_id   text PRIMARY KEY,
    account_no    text NOT NULL REFERENCES ops.accounts,
    origin        text NOT NULL,
    destination   text NOT NULL,
    carrier       text NOT NULL,
    status        text NOT NULL,
    promised_date date NOT NULL,
    created_at    timestamp NOT NULL,
    delivered_at  timestamp,
    updated_at    timestamp NOT NULL
);

-- Without this, every incremental extract is a full table scan.
CREATE INDEX shipments_updated_at ON ops.shipments (updated_at);
