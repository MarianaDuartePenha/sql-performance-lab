"""Conexão e schema SQLite equivalente ao modelo PostgreSQL de loja_01."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS customers (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    email       TEXT NOT NULL UNIQUE,
    cpf         TEXT NOT NULL UNIQUE,
    created_at  TEXT NOT NULL,
    city        TEXT NOT NULL,
    state       TEXT NOT NULL CHECK (length(state) = 2)
);

CREATE TABLE IF NOT EXISTS products (
    id          INTEGER PRIMARY KEY,
    sku         TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    category    TEXT NOT NULL,
    unit_price  NUMERIC NOT NULL CHECK (unit_price >= 0),
    active      INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
);

CREATE TABLE IF NOT EXISTS orders (
    id            INTEGER PRIMARY KEY,
    customer_id   INTEGER NOT NULL REFERENCES customers(id),
    status        TEXT NOT NULL CHECK (status IN ('pending', 'paid', 'cancelled')),
    channel       TEXT NOT NULL CHECK (channel IN ('web', 'app', 'store')),
    created_at    TEXT NOT NULL,
    total_amount  NUMERIC NOT NULL DEFAULT 0 CHECK (total_amount >= 0)
);

CREATE TABLE IF NOT EXISTS order_items (
    id          INTEGER PRIMARY KEY,
    order_id    INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    product_id  INTEGER NOT NULL REFERENCES products(id),
    quantity    INTEGER NOT NULL CHECK (quantity > 0),
    unit_price  NUMERIC NOT NULL CHECK (unit_price >= 0),
    discount    NUMERIC NOT NULL DEFAULT 0 CHECK (discount >= 0)
);

CREATE TABLE IF NOT EXISTS payments (
    id           INTEGER PRIMARY KEY,
    order_id     INTEGER NOT NULL REFERENCES orders(id),
    method       TEXT NOT NULL CHECK (method IN ('pix', 'boleto', 'card')),
    status       TEXT NOT NULL CHECK (status IN ('pending', 'paid', 'refunded')),
    amount       NUMERIC NOT NULL CHECK (amount >= 0),
    paid_at      TEXT,
    refunded_at  TEXT,
    CHECK (status <> 'paid' OR paid_at IS NOT NULL),
    CHECK (status <> 'refunded' OR (paid_at IS NOT NULL AND refunded_at IS NOT NULL))
);
"""

INDEX_SQL = """
-- Um pedido pode ter no máximo um pagamento confirmado; o índice parcial é
-- menor que um índice completo e serve de caminho de join para receita.
CREATE UNIQUE INDEX IF NOT EXISTS uq_payments_paid_order
    ON payments (order_id) WHERE status = 'paid';

-- Receita e coorte filtram status='paid' e varrem/ordenam paid_at.
CREATE INDEX IF NOT EXISTS idx_payments_paid_at
    ON payments (paid_at) WHERE status = 'paid';

-- Anti-join de clientes sem compra e histórico por cliente; composto para
-- cobrir customer_id + janela de created_at.
CREATE INDEX IF NOT EXISTS idx_orders_customer_created
    ON orders (customer_id, created_at);

-- Agregações por pedido e top produtos usam dois caminhos distintos.
CREATE INDEX IF NOT EXISTS idx_order_items_order
    ON order_items (order_id);
CREATE INDEX IF NOT EXISTS idx_order_items_product
    ON order_items (product_id);
"""

_TABLES_REVERSE_FK = ("payments", "order_items", "orders", "products", "customers")
_DROP_QUERIES = {
    "payments": "DROP TABLE IF EXISTS payments",
    "order_items": "DROP TABLE IF EXISTS order_items",
    "orders": "DROP TABLE IF EXISTS orders",
    "products": "DROP TABLE IF EXISTS products",
    "customers": "DROP TABLE IF EXISTS customers",
}
_COUNT_QUERIES = {
    "payments": "SELECT COUNT(*) FROM payments",
    "order_items": "SELECT COUNT(*) FROM order_items",
    "orders": "SELECT COUNT(*) FROM orders",
    "products": "SELECT COUNT(*) FROM products",
    "customers": "SELECT COUNT(*) FROM customers",
}


def connect(database: str | Path = ":memory:") -> sqlite3.Connection:
    """Abre SQLite com foreign keys e row factory por nome."""
    target = str(database)
    if target != ":memory:":
        Path(target).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(target)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    if target != ":memory:":
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA synchronous = NORMAL")
    return connection


def create_schema(connection: sqlite3.Connection, *, indexes: bool = True) -> None:
    """Cria as tabelas; ``indexes=False`` isola o efeito do tuning no bench."""
    connection.executescript(SCHEMA_SQL)
    if indexes:
        connection.executescript(INDEX_SQL)
    connection.commit()


def reset_schema(connection: sqlite3.Connection, *, indexes: bool = True) -> None:
    """Remove e recria o schema (útil para demo e bench)."""
    for table in _TABLES_REVERSE_FK:
        connection.execute(_DROP_QUERIES[table])
    connection.commit()
    create_schema(connection, indexes=indexes)


def count_rows(connection: sqlite3.Connection) -> dict[str, int]:
    """Contagem por tabela, usada no relatório de benchmark."""
    return {
        table: int(connection.execute(_COUNT_QUERIES[table]).fetchone()[0])
        for table in _TABLES_REVERSE_FK
    }


@contextmanager
def session(database: str | Path = ":memory:") -> Iterator[sqlite3.Connection]:
    """Context manager que garante fechamento da conexão."""
    connection = connect(database)
    try:
        yield connection
    finally:
        connection.close()
