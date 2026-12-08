-- loja_01 — schema base PostgreSQL 16
-- Modelo de e-commerce usado pelo laboratório de performance.
-- Execute em um banco limpo: psql -v ON_ERROR_STOP=1 -f migrations/001_init.sql

BEGIN;

CREATE TABLE customers (
    id          BIGSERIAL PRIMARY KEY,
    name        VARCHAR(120) NOT NULL,
    email       VARCHAR(255) NOT NULL,
    cpf         CHAR(14) NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    city        VARCHAR(80) NOT NULL,
    state       CHAR(2) NOT NULL,
    CONSTRAINT uq_customers_email UNIQUE (email),
    CONSTRAINT uq_customers_cpf UNIQUE (cpf),
    CONSTRAINT ck_customers_state CHECK (state ~ '^[A-Z]{2}$')
);

CREATE TABLE products (
    id          BIGSERIAL PRIMARY KEY,
    sku         VARCHAR(40) NOT NULL,
    name        VARCHAR(160) NOT NULL,
    category    VARCHAR(40) NOT NULL,
    unit_price  NUMERIC(14, 2) NOT NULL,
    active      BOOLEAN NOT NULL DEFAULT TRUE,
    CONSTRAINT uq_products_sku UNIQUE (sku),
    CONSTRAINT ck_products_price CHECK (unit_price >= 0)
);

CREATE TABLE orders (
    id            BIGSERIAL PRIMARY KEY,
    customer_id   BIGINT NOT NULL,
    status        VARCHAR(20) NOT NULL,
    channel       VARCHAR(20) NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    total_amount  NUMERIC(14, 2) NOT NULL DEFAULT 0,
    CONSTRAINT fk_orders_customer FOREIGN KEY (customer_id) REFERENCES customers(id),
    CONSTRAINT ck_orders_status CHECK (status IN ('pending', 'paid', 'cancelled')),
    CONSTRAINT ck_orders_channel CHECK (channel IN ('web', 'app', 'store')),
    CONSTRAINT ck_orders_total CHECK (total_amount >= 0)
);

CREATE TABLE order_items (
    id          BIGSERIAL PRIMARY KEY,
    order_id    BIGINT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    product_id  BIGINT NOT NULL REFERENCES products(id),
    quantity    INTEGER NOT NULL,
    unit_price  NUMERIC(14, 2) NOT NULL,
    discount    NUMERIC(14, 2) NOT NULL DEFAULT 0,
    CONSTRAINT ck_items_quantity CHECK (quantity > 0),
    CONSTRAINT ck_items_price CHECK (unit_price >= 0),
    CONSTRAINT ck_items_discount CHECK (discount >= 0)
);

CREATE TABLE payments (
    id           BIGSERIAL PRIMARY KEY,
    order_id     BIGINT NOT NULL REFERENCES orders(id),
    method       VARCHAR(20) NOT NULL,
    status       VARCHAR(20) NOT NULL,
    amount       NUMERIC(14, 2) NOT NULL,
    paid_at      TIMESTAMPTZ,
    refunded_at  TIMESTAMPTZ,
    CONSTRAINT ck_payments_method CHECK (method IN ('pix', 'boleto', 'card')),
    CONSTRAINT ck_payments_status CHECK (status IN ('pending', 'paid', 'refunded')),
    CONSTRAINT ck_payments_amount CHECK (amount >= 0),
    CONSTRAINT ck_payments_paid_at CHECK (status <> 'paid' OR paid_at IS NOT NULL),
    CONSTRAINT ck_payments_refund CHECK (
        status <> 'refunded' OR (paid_at IS NOT NULL AND refunded_at IS NOT NULL)
    )
);

COMMIT;
