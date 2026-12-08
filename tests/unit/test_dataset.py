"""Testes da geração determinística e do schema."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from sql_perf_lab.infrastructure.database import (
    connect,
    count_rows,
    create_schema,
    reset_schema,
    session,
)
from sql_perf_lab.infrastructure.dataset import (
    DatasetSizes,
    generate_dataset,
    rebuild_dataset,
)


def _checksum(connection: sqlite3.Connection) -> tuple[int, float, int, float]:
    orders = connection.execute(
        "SELECT COUNT(*), COALESCE(SUM(total_amount), 0) FROM orders"
    ).fetchone()
    items = connection.execute(
        "SELECT COUNT(*), COALESCE(SUM(quantity * unit_price - discount), 0) FROM order_items"
    ).fetchone()
    return (int(orders[0]), float(orders[1]), int(items[0]), float(items[1]))


def test_generation_is_deterministic_for_same_seed() -> None:
    sizes = DatasetSizes(customers=30, products=12, orders=60)
    first = connect(":memory:")
    second = connect(":memory:")
    try:
        counts_a = generate_dataset(first, sizes=sizes, seed=7)
        counts_b = generate_dataset(second, sizes=sizes, seed=7)
        assert counts_a == counts_b
        assert counts_a["customers"] == 30
        assert counts_a["orders"] == 60
        assert counts_a["order_items"] > 0
        assert _checksum(first) == _checksum(second)
    finally:
        first.close()
        second.close()


def test_different_seed_changes_data() -> None:
    sizes = DatasetSizes(customers=20, products=10, orders=30)
    first = connect(":memory:")
    second = connect(":memory:")
    try:
        generate_dataset(first, sizes=sizes, seed=1)
        generate_dataset(second, sizes=sizes, seed=2)
        assert _checksum(first) != _checksum(second)
    finally:
        first.close()
        second.close()


def test_dataset_contains_edge_cases() -> None:
    connection = connect(":memory:")
    try:
        generate_dataset(
            connection, sizes=DatasetSizes(customers=100, products=20, orders=500), seed=11
        )
        refunded = connection.execute(
            "SELECT COUNT(*) FROM payments WHERE status = 'refunded'"
        ).fetchone()[0]
        pending = connection.execute(
            "SELECT COUNT(*) FROM payments WHERE status = 'pending'"
        ).fetchone()[0]
        without_items = connection.execute(
            "SELECT COUNT(*) FROM orders o"
            " WHERE NOT EXISTS (SELECT 1 FROM order_items i WHERE i.order_id = o.id)"
        ).fetchone()[0]
        assert refunded > 0
        assert pending > 0
        assert without_items > 0
    finally:
        connection.close()


def test_count_rows_and_indexes() -> None:
    connection = connect(":memory:")
    try:
        create_schema(connection, indexes=False)
        indexes_without = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'index' AND name LIKE 'idx_%'"
        ).fetchall()
        assert indexes_without == []
        create_schema(connection, indexes=True)
        indexes_with = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index'"
            ).fetchall()
        }
        assert {
            "uq_payments_paid_order",
            "idx_payments_paid_at",
            "idx_orders_customer_created",
            "idx_order_items_order",
            "idx_order_items_product",
        }.issubset(indexes_with)
        counts = count_rows(connection)
        assert counts == {
            "customers": 0,
            "products": 0,
            "orders": 0,
            "order_items": 0,
            "payments": 0,
        }
    finally:
        connection.close()


def test_rebuild_and_reset_schema() -> None:
    connection = connect(":memory:")
    try:
        counts = rebuild_dataset(
            connection, sizes=DatasetSizes(customers=5, products=5, orders=10), seed=3
        )
        assert counts["customers"] == 5
        reset_schema(connection)
        assert count_rows(connection)["orders"] == 0
    finally:
        connection.close()


def test_session_context_manager(tmp_path: Path) -> None:
    path = str(tmp_path / "loja.db")
    with session(path) as connection:
        create_schema(connection)
        connection.execute(
            "INSERT INTO customers VALUES (1, 'C', 'c@loja01.example', '000.000.000-00',"
            " '2024-01-01', 'Sao Paulo', 'SP')"
        )
        connection.commit()
    with session(path) as reopened:
        assert reopened.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 1


def test_invalid_sizes() -> None:
    with pytest.raises(ValueError):
        DatasetSizes(customers=0)
    with pytest.raises(ValueError):
        DatasetSizes(products=0)
    with pytest.raises(ValueError):
        DatasetSizes(orders=0)
