"""Fixtures com dataset pequeno, determinístico e com casos de borda."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator

import pytest

from sql_perf_lab.infrastructure.database import connect, create_schema


def _seed_small(connection: sqlite3.Connection) -> None:
    customers = [
        (
            1,
            "Cliente 1",
            "cliente1@loja01.example",
            "000.000.000-01",
            "2023-12-01 10:00:00",
            "Sao Paulo",
            "SP",
        ),
        (
            2,
            "Cliente 2",
            "cliente2@loja01.example",
            "000.000.000-02",
            "2023-12-02 10:00:00",
            "Rio de Janeiro",
            "RJ",
        ),
        (
            3,
            "Cliente 3",
            "cliente3@loja01.example",
            "000.000.000-03",
            "2023-12-03 10:00:00",
            "Curitiba",
            "PR",
        ),
        (
            4,
            "Cliente 4",
            "cliente4@loja01.example",
            "000.000.000-04",
            "2023-12-04 10:00:00",
            "Recife",
            "PE",
        ),
        (
            5,
            "Cliente 5",
            "cliente5@loja01.example",
            "000.000.000-05",
            "2023-12-05 10:00:00",
            "Salvador",
            "BA",
        ),
        (
            6,
            "Cliente 6",
            "cliente6@loja01.example",
            "000.000.000-06",
            "2023-12-06 10:00:00",
            "Fortaleza",
            "CE",
        ),
        (
            7,
            "Cliente 7",
            "cliente7@loja01.example",
            "000.000.000-07",
            "2023-12-07 10:00:00",
            "Belo Horizonte",
            "MG",
        ),
        (
            8,
            "Cliente 8",
            "cliente8@loja01.example",
            "000.000.000-08",
            "2023-12-08 10:00:00",
            "Porto Alegre",
            "RS",
        ),
        (
            9,
            "Cliente 9",
            "cliente9@loja01.example",
            "000.000.000-09",
            "2023-12-09 10:00:00",
            "Sao Paulo",
            "SP",
        ),
    ]
    products = [
        (1, "SKU-00001", "Produto 1", "casa", 10.0, 1),
        (2, "SKU-00002", "Produto 2", "moda", 20.0, 1),
        (3, "SKU-00003", "Produto 3", "livros", 30.0, 0),
    ]
    orders = [
        (1, 2, "paid", "web", "2024-01-10 10:00:00", 20.0),
        (2, 2, "paid", "app", "2024-02-15 10:00:00", 20.0),
        (3, 3, "paid", "web", "2024-01-20 10:00:00", 30.0),
        (4, 4, "paid", "store", "2024-02-01 10:00:00", 20.0),
        (5, 5, "pending", "web", "2024-02-05 10:00:00", 10.0),
        (6, 6, "paid", "app", "2024-02-10 10:00:00", 0.0),
        (7, 7, "cancelled", "web", "2024-02-20 10:00:00", 20.0),
        (8, 3, "paid", "app", "2024-03-10 10:00:00", 40.0),
    ]
    items = [
        (1, 1, 1, 2, 10.0, 0.0),
        (2, 2, 2, 1, 20.0, 0.0),
        (3, 3, 1, 3, 10.0, 0.0),
        (4, 4, 2, 1, 20.0, 0.0),
        (5, 5, 1, 1, 10.0, 0.0),
        (6, 7, 2, 1, 20.0, 0.0),
        (7, 8, 2, 2, 20.0, 0.0),
    ]
    payments = [
        (1, 1, "pix", "paid", 20.0, "2024-01-10 10:00:00", None),
        (2, 2, "card", "paid", 20.0, "2024-02-15 10:00:00", None),
        (3, 3, "boleto", "paid", 30.0, "2024-01-20 10:00:00", None),
        (4, 4, "card", "refunded", 20.0, "2024-02-01 10:00:00", "2024-02-10 10:00:00"),
        (5, 5, "pix", "pending", 10.0, None, None),
        (6, 6, "pix", "paid", 0.0, "2024-02-10 10:00:00", None),
        (7, 8, "card", "paid", 40.0, "2024-03-10 10:00:00", None),
    ]
    connection.executemany("INSERT INTO customers VALUES (?, ?, ?, ?, ?, ?, ?)", customers)
    connection.executemany("INSERT INTO products VALUES (?, ?, ?, ?, ?, ?)", products)
    connection.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?)", orders)
    connection.executemany("INSERT INTO order_items VALUES (?, ?, ?, ?, ?, ?)", items)
    connection.executemany("INSERT INTO payments VALUES (?, ?, ?, ?, ?, ?, ?)", payments)
    connection.commit()


@pytest.fixture
def connection() -> Iterator[sqlite3.Connection]:
    """Banco SQLite em memória com schema e dataset de borda."""
    conn = connect(":memory:")
    create_schema(conn, indexes=True)
    _seed_small(conn)
    try:
        yield conn
    finally:
        conn.close()
