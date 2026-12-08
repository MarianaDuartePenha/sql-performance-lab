"""Testes dos relatórios analíticos contra o dataset determinístico."""

from __future__ import annotations

import sqlite3
from decimal import Decimal

import pytest

from sql_perf_lab.application.analytics import (
    QUERY_NAMES,
    average_ticket,
    cohort,
    customers_without_purchase,
    query_sql,
    revenue_by_month,
    run_all,
    top_products,
)
from sql_perf_lab.domain.privacy import mask_email, mask_name
from sql_perf_lab.infrastructure.database import connect, create_schema


def test_revenue_by_month_excludes_refunded_pending_and_cancelled(
    connection: sqlite3.Connection,
) -> None:
    rows = revenue_by_month(connection)
    assert [(row.month, row.revenue, row.paid_orders) for row in rows] == [
        ("2024-01", Decimal("50.00"), 2),
        ("2024-02", Decimal("20.00"), 2),
        ("2024-03", Decimal("40.00"), 1),
    ]


def test_top_products_excludes_refunded_and_cancelled(connection: sqlite3.Connection) -> None:
    rows = top_products(connection, limit=10)
    assert [(row.product_id, row.units, row.revenue) for row in rows] == [
        (2, 3, Decimal("60.00")),
        (1, 5, Decimal("50.00")),
    ]
    assert top_products(connection, limit=1)[0].product_id == 2


@pytest.mark.parametrize("limit", [0, -1])
def test_top_products_rejects_non_positive_limit(
    connection: sqlite3.Connection, limit: int
) -> None:
    with pytest.raises(ValueError, match="limit"):
        top_products(connection, limit=limit)


def test_customers_without_purchase_uses_left_join_and_masks_pii(
    connection: sqlite3.Connection,
) -> None:
    rows = customers_without_purchase(connection, limit=10)
    assert [row.customer_id for row in rows] == [1, 8, 9]
    assert all(row.masked_email == "c***@loja01.example" for row in rows)
    assert all(row.masked_name == "C***" for row in rows)


def test_customer_with_cancelled_order_is_not_without_purchase(
    connection: sqlite3.Connection,
) -> None:
    ids = [row.customer_id for row in customers_without_purchase(connection, limit=100)]
    assert 7 not in ids


def test_average_ticket_excludes_order_without_items(connection: sqlite3.Connection) -> None:
    result = average_ticket(connection)
    assert result.average_ticket == Decimal("27.50")
    assert result.order_count == 4


def test_cohort_retention(connection: sqlite3.Connection) -> None:
    rows = cohort(connection)
    assert len(rows) == 3
    first = rows[0]
    assert first.cohort_month == "2024-01"
    assert first.activity_month == "2024-01"
    assert first.month_index == 0
    assert first.active_customers == 2
    assert first.cohort_size == 2
    assert first.retention_pct == Decimal("100.00")
    assert first.revenue == Decimal("50.00")

    second = rows[1]
    assert second.month_index == 1
    assert second.active_customers == 1
    assert second.retention_pct == Decimal("50.00")
    assert second.revenue == Decimal("20.00")

    third = rows[2]
    assert third.month_index == 2
    assert third.revenue == Decimal("40.00")


def test_empty_database_returns_empty_results() -> None:
    empty = connect(":memory:")
    create_schema(empty)
    try:
        assert revenue_by_month(empty) == []
        assert top_products(empty) == []
        assert customers_without_purchase(empty) == []
        assert cohort(empty) == []
        ticket = average_ticket(empty)
        assert ticket.average_ticket == Decimal("0.00")
        assert ticket.order_count == 0
    finally:
        empty.close()


def test_run_all_returns_serializable_sections(connection: sqlite3.Connection) -> None:
    payload = run_all(connection, limit=5)
    assert set(payload) == {
        "revenue_by_month",
        "top_products",
        "customers_without_purchase",
        "average_ticket",
        "cohort",
    }
    assert payload["average_ticket"]["average_ticket"] == "27.50"  # type: ignore[index]


def test_query_sql_validation() -> None:
    assert "payments" in query_sql("revenue_by_month")
    assert "to_char" in query_sql("revenue_by_month", "postgres")
    with pytest.raises(KeyError):
        query_sql("nao_existe")
    with pytest.raises(ValueError):
        query_sql("revenue_by_month", "oracle")  # type: ignore[arg-type]
    assert set(QUERY_NAMES) == {
        "revenue_by_month",
        "top_products",
        "customers_without_purchase",
        "average_ticket",
        "cohort",
    }


def test_privacy_masks() -> None:
    assert mask_email("maria.souza@loja01.example") == "m***@loja01.example"
    assert mask_email("sem-arroba") == "***"
    assert mask_name("  Cliente 9 ") == "C***"
    assert mask_name("   ") == "***"
