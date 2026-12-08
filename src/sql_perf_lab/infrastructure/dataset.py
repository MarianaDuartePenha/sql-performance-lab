"""Geração determinística de dataset sintético (sem dados reais).

O dataset é gerado com ``random.Random(seed)`` e nomes/e-mails/CPFs claramente
fictícios. Nenhum dado de pessoa real é usado.
"""

from __future__ import annotations

import random
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sql_perf_lab.infrastructure.database import reset_schema

_CATEGORIES = (
    "eletronicos",
    "casa",
    "moda",
    "livros",
    "esporte",
    "beleza",
    "pet",
    "mercado",
)
_CITIES = (
    ("Sao Paulo", "SP"),
    ("Rio de Janeiro", "RJ"),
    ("Belo Horizonte", "MG"),
    ("Curitiba", "PR"),
    ("Porto Alegre", "RS"),
    ("Recife", "PE"),
    ("Salvador", "BA"),
    ("Fortaleza", "CE"),
)
_CHANNELS = ("web", "app", "store")
_METHODS = ("pix", "card", "boleto")

ProductRow = tuple[int, str, str, str, float, int]
_DELETE_QUERIES = {
    "payments": "DELETE FROM payments",
    "order_items": "DELETE FROM order_items",
    "orders": "DELETE FROM orders",
    "products": "DELETE FROM products",
    "customers": "DELETE FROM customers",
}


@dataclass(frozen=True, slots=True)
class DatasetSizes:
    """Tamanho do dataset a gerar."""

    customers: int = 10_000
    products: int = 400
    orders: int = 50_000

    def __post_init__(self) -> None:
        if not 1 <= self.customers <= 1_000_000:
            raise ValueError("customers deve estar entre 1 e 1.000.000")
        if not 1 <= self.products <= 100_000:
            raise ValueError("products deve estar entre 1 e 100.000")
        if not 1 <= self.orders <= 5_000_000:
            raise ValueError("orders deve estar entre 1 e 5.000.000")


def _format_cpf(index: int) -> str:
    """CPF sintético e único, no formato 000.XXX.XXX-XX."""
    digits = f"{index:011d}"
    return f"{digits[:3]}.{digits[3:6]}.{digits[6:9]}-{digits[9:]}"


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")


def _customer_rows(rng: random.Random, sizes: DatasetSizes) -> list[tuple[object, ...]]:
    rows: list[tuple[object, ...]] = []
    base = datetime(2023, 1, 1, tzinfo=UTC)
    for index in range(1, sizes.customers + 1):
        city, state = _CITIES[rng.randrange(len(_CITIES))]
        created = base + timedelta(days=rng.randrange(0, 730), minutes=rng.randrange(0, 1440))
        rows.append(
            (
                index,
                f"Cliente {index:05d}",
                f"cliente{index:05d}@loja01.example",
                _format_cpf(index),
                _iso(created),
                city,
                state,
            )
        )
    return rows


def _product_rows(rng: random.Random, sizes: DatasetSizes) -> list[ProductRow]:
    rows: list[ProductRow] = []
    for index in range(1, sizes.products + 1):
        price = round(rng.uniform(5.0, 500.0), 2)
        rows.append(
            (
                index,
                f"SKU-{index:05d}",
                f"Produto {index:03d}",
                _CATEGORIES[index % len(_CATEGORIES)],
                price,
                1 if rng.random() > 0.08 else 0,
            )
        )
    return rows


def _order_payloads(
    rng: random.Random, sizes: DatasetSizes, product_rows: list[ProductRow]
) -> tuple[
    list[tuple[object, ...]],
    list[tuple[object, ...]],
    list[tuple[object, ...]],
]:
    orders: list[tuple[object, ...]] = []
    items: list[tuple[object, ...]] = []
    payments: list[tuple[object, ...]] = []
    base = datetime(2024, 1, 1, tzinfo=UTC)
    item_id = 0
    payment_id = 0

    for order_id in range(1, sizes.orders + 1):
        customer_id = rng.randrange(1, sizes.customers + 1)
        created = base + timedelta(days=rng.randrange(0, 545), minutes=rng.randrange(0, 1440))
        status = rng.choices(("paid", "pending", "cancelled"), weights=(90, 5, 5))[0]
        channel = _CHANNELS[rng.randrange(len(_CHANNELS))]

        item_count = rng.choices((0, 1, 2, 3, 4, 5), weights=(2, 25, 35, 25, 10, 3))[0]
        selected = rng.sample(product_rows, k=item_count)
        order_total = 0.0
        for product in selected:
            item_id += 1
            unit_price = float(product[4])
            quantity = rng.randrange(1, 5)
            subtotal = round(quantity * unit_price, 2)
            discount = round(subtotal * rng.choice((0.0, 0.0, 0.05, 0.1)), 2)
            order_total = round(order_total + subtotal - discount, 2)
            items.append((item_id, order_id, int(product[0]), quantity, unit_price, discount))

        orders.append((order_id, customer_id, status, channel, _iso(created), order_total))

        if status == "cancelled":
            continue

        payment_id += 1
        method = _METHODS[rng.randrange(len(_METHODS))]
        if status == "pending":
            payments.append((payment_id, order_id, method, "pending", order_total, None, None))
            continue

        paid_at = created + timedelta(hours=rng.randrange(0, 49))
        if rng.random() < 0.03:
            refunded_at = paid_at + timedelta(days=rng.randrange(1, 16))
            payments.append(
                (
                    payment_id,
                    order_id,
                    method,
                    "refunded",
                    order_total,
                    _iso(paid_at),
                    _iso(refunded_at),
                )
            )
        else:
            payments.append(
                (payment_id, order_id, method, "paid", order_total, _iso(paid_at), None)
            )
    return orders, items, payments


def generate_dataset(
    connection: sqlite3.Connection,
    *,
    sizes: DatasetSizes | None = None,
    seed: int = 42,
    indexes: bool = True,
) -> dict[str, int]:
    """Gera o dataset completo e retorna a contagem por tabela.

    O processo é determinístico para o mesmo ``seed`` e ``sizes``. Tabelas
    existentes são limpas antes da carga. ``indexes=False`` cria o schema sem
    os índices de tuning, cenário "antes" do benchmark.
    """
    effective = sizes or DatasetSizes()
    rng = random.Random(seed)  # nosec B311 — dados sintéticos, não criptografia

    reset_schema(connection, indexes=indexes)
    for table in ("payments", "order_items", "orders", "products", "customers"):
        connection.execute(_DELETE_QUERIES[table])
    connection.commit()

    customers = _customer_rows(rng, effective)
    products = _product_rows(rng, effective)
    orders, items, payments = _order_payloads(rng, effective, products)

    connection.executemany(
        "INSERT INTO customers (id, name, email, cpf, created_at, city, state)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        customers,
    )
    connection.executemany(
        "INSERT INTO products (id, sku, name, category, unit_price, active)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        products,
    )
    connection.executemany(
        "INSERT INTO orders (id, customer_id, status, channel, created_at, total_amount)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        orders,
    )
    connection.executemany(
        "INSERT INTO order_items (id, order_id, product_id, quantity, unit_price, discount)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        items,
    )
    connection.executemany(
        "INSERT INTO payments (id, order_id, method, status, amount, paid_at, refunded_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        payments,
    )
    connection.commit()
    # Estatísticas para o planejador; não altera os dados.
    connection.execute("ANALYZE")
    connection.commit()
    return {
        "customers": len(customers),
        "products": len(products),
        "orders": len(orders),
        "order_items": len(items),
        "payments": len(payments),
    }


def rebuild_dataset(
    connection: sqlite3.Connection, *, sizes: DatasetSizes | None = None, seed: int = 42
) -> dict[str, int]:
    """Recria o schema com índices e gera o dataset (atalho para a CLI)."""
    return generate_dataset(connection, sizes=sizes, seed=seed, indexes=True)
