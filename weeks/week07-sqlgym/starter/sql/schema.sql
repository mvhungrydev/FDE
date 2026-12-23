-- ShipFast: a small online retailer that runs its own deliveries.
DROP TABLE IF EXISTS events, tickets, shipments, order_items, orders, products, customers CASCADE;

CREATE TABLE customers (
    customer_id  integer PRIMARY KEY,
    name         text NOT NULL,
    email        text,                    -- NULL for some legacy accounts
    city         text NOT NULL,
    state        char(2) NOT NULL,
    segment      text NOT NULL CHECK (segment IN ('retail', 'smb', 'enterprise')),
    signup_date  date NOT NULL
);

CREATE TABLE products (
    product_id   integer PRIMARY KEY,
    name         text NOT NULL,
    category     text NOT NULL,
    unit_price   numeric(10, 2) NOT NULL CHECK (unit_price > 0)
);

CREATE TABLE orders (
    order_id     integer PRIMARY KEY,
    customer_id  integer NOT NULL REFERENCES customers,
    ordered_at   timestamptz NOT NULL,
    status       text NOT NULL CHECK (status IN ('placed', 'shipped', 'delivered', 'cancelled', 'returned'))
);

CREATE TABLE order_items (
    order_id     integer NOT NULL REFERENCES orders,
    product_id   integer NOT NULL REFERENCES products,
    quantity     integer NOT NULL CHECK (quantity > 0),
    unit_price   numeric(10, 2) NOT NULL,  -- price at the time of the order
    PRIMARY KEY (order_id, product_id)
);

CREATE TABLE shipments (
    shipment_id  integer PRIMARY KEY,
    order_id     integer NOT NULL UNIQUE REFERENCES orders,
    carrier      text NOT NULL,
    shipped_at   timestamptz NOT NULL,
    promised_by  date NOT NULL,
    delivered_at timestamptz              -- NULL while in transit
);

CREATE TABLE tickets (
    ticket_id    integer PRIMARY KEY,
    customer_id  integer NOT NULL REFERENCES customers,
    order_id     integer REFERENCES orders, -- NULL when not about an order
    opened_at    timestamptz NOT NULL,
    closed_at    timestamptz,
    priority     text NOT NULL CHECK (priority IN ('low', 'normal', 'high', 'urgent')),
    topic        text NOT NULL
);

-- A large clickstream table for the performance exercise. No indexes on purpose.
CREATE TABLE events (
    event_id     bigint PRIMARY KEY,
    customer_id  integer NOT NULL,
    event_type   text NOT NULL,
    occurred_at  timestamptz NOT NULL
);
