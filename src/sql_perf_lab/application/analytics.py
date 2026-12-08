"""Consultas analíticas com variantes SQLite e PostgreSQL.

Todas as consultas usam parâmetros (``?``/``%s``) para limites e nunca
interpolam entrada de usuário. A variante PostgreSQL é a mesma lógica usada
nas migrations de produção; a SQLite é usada nos testes e no benchmark local.
"""

from __future__ import annotations

import sqlite3
from decimal import Decimal
from typing import Literal

from sql_perf_lab.domain.models import (
    AverageTicket,
    CohortRow,
    CustomerWithoutPurchase,
    RevenueByMonth,
    TopProduct,
)
from sql_perf_lab.domain.privacy import mask_email, mask_name

Dialect = Literal["sqlite", "postgres"]

_ZERO = Decimal("0.00")


def _money(value: object) -> Decimal:
    if value is None:
        return _ZERO
    return Decimal(str(value)).quantize(Decimal("0.01"))


QUERIES: dict[str, dict[Dialect, str]] = {
    "revenue_by_month": {
        "sqlite": """
            SELECT strftime('%Y-%m', p.paid_at) AS month,
                   ROUND(SUM(p.amount), 2) AS revenue,
                   COUNT(DISTINCT o.id) AS paid_orders
            FROM payments p
            JOIN orders o ON o.id = p.order_id
            WHERE p.status = 'paid'
              AND o.status <> 'cancelled'
            GROUP BY strftime('%Y-%m', p.paid_at)
            ORDER BY month
        """,
        "postgres": """
            SELECT to_char(date_trunc('month', p.paid_at), 'YYYY-MM') AS month,
                   ROUND(SUM(p.amount), 2) AS revenue,
                   COUNT(DISTINCT o.id) AS paid_orders
            FROM payments p
            JOIN orders o ON o.id = p.order_id
            WHERE p.status = 'paid'
              AND o.status <> 'cancelled'
            GROUP BY date_trunc('month', p.paid_at)
            ORDER BY 1
        """,
    },
    "top_products": {
        "sqlite": """
            SELECT pr.id AS product_id,
                   pr.name,
                   pr.category,
                   CAST(SUM(oi.quantity) AS INTEGER) AS units,
                   ROUND(SUM(oi.quantity * oi.unit_price - oi.discount), 2) AS revenue
            FROM order_items oi
            JOIN orders o ON o.id = oi.order_id
            JOIN products pr ON pr.id = oi.product_id
            JOIN payments p ON p.order_id = o.id AND p.status = 'paid'
            WHERE o.status <> 'cancelled'
            GROUP BY pr.id, pr.name, pr.category
            ORDER BY revenue DESC, pr.id
            LIMIT ?
        """,
        "postgres": """
            SELECT pr.id AS product_id,
                   pr.name,
                   pr.category,
                   SUM(oi.quantity)::bigint AS units,
                   ROUND(SUM(oi.quantity * oi.unit_price - oi.discount), 2) AS revenue
            FROM order_items oi
            JOIN orders o ON o.id = oi.order_id
            JOIN products pr ON pr.id = oi.product_id
            JOIN payments p ON p.order_id = o.id AND p.status = 'paid'
            WHERE o.status <> 'cancelled'
            GROUP BY pr.id, pr.name, pr.category
            ORDER BY revenue DESC, pr.id
            LIMIT %s
        """,
    },
    "customers_without_purchase": {
        "sqlite": """
            SELECT c.id AS customer_id, c.name, c.email, c.created_at
            FROM customers c
            LEFT JOIN orders o ON o.customer_id = c.id
            WHERE o.id IS NULL
            ORDER BY c.id
            LIMIT ?
        """,
        "postgres": """
            SELECT c.id AS customer_id, c.name, c.email, c.created_at
            FROM customers c
            LEFT JOIN orders o ON o.customer_id = c.id
            WHERE o.id IS NULL
            ORDER BY c.id
            LIMIT %s
        """,
    },
    "average_ticket": {
        "sqlite": """
            SELECT ROUND(AVG(t.order_total), 2) AS average_ticket,
                   COUNT(*) AS order_count
            FROM (
                SELECT o.id AS order_id,
                       SUM(oi.quantity * oi.unit_price - oi.discount) AS order_total
                FROM orders o
                JOIN order_items oi ON oi.order_id = o.id
                JOIN payments p ON p.order_id = o.id AND p.status = 'paid'
                WHERE o.status <> 'cancelled'
                GROUP BY o.id
            ) t
        """,
        "postgres": """
            SELECT ROUND(AVG(t.order_total), 2) AS average_ticket,
                   COUNT(*) AS order_count
            FROM (
                SELECT o.id AS order_id,
                       SUM(oi.quantity * oi.unit_price - oi.discount) AS order_total
                FROM orders o
                JOIN order_items oi ON oi.order_id = o.id
                JOIN payments p ON p.order_id = o.id AND p.status = 'paid'
                WHERE o.status <> 'cancelled'
                GROUP BY o.id
            ) t
        """,
    },
    "cohort": {
        "sqlite": """
            WITH first_purchase AS (
                SELECT o.customer_id AS customer_id,
                       MIN(strftime('%Y-%m', p.paid_at)) AS cohort_month
                FROM orders o
                JOIN payments p ON p.order_id = o.id AND p.status = 'paid'
                WHERE o.status <> 'cancelled'
                GROUP BY o.customer_id
            ),
            cohort_size AS (
                SELECT cohort_month, COUNT(*) AS cohort_size
                FROM first_purchase
                GROUP BY cohort_month
            ),
            activity AS (
                SELECT o.customer_id AS customer_id,
                       strftime('%Y-%m', p.paid_at) AS activity_month,
                       SUM(oi.quantity * oi.unit_price - oi.discount) AS revenue
                FROM orders o
                JOIN payments p ON p.order_id = o.id AND p.status = 'paid'
                JOIN order_items oi ON oi.order_id = o.id
                WHERE o.status <> 'cancelled'
                GROUP BY o.customer_id, strftime('%Y-%m', p.paid_at)
            ),
            enriched AS (
                SELECT f.cohort_month AS cohort_month,
                       a.activity_month AS activity_month,
                       (
                           (CAST(substr(a.activity_month, 1, 4) AS INTEGER)
                            - CAST(substr(f.cohort_month, 1, 4) AS INTEGER)) * 12
                           + (CAST(substr(a.activity_month, 6, 2) AS INTEGER)
                              - CAST(substr(f.cohort_month, 6, 2) AS INTEGER))
                       ) AS month_index,
                       a.customer_id AS customer_id,
                       a.revenue AS revenue
                FROM activity a
                JOIN first_purchase f ON f.customer_id = a.customer_id
            )
            SELECT e.cohort_month,
                   e.activity_month,
                   e.month_index,
                   COUNT(DISTINCT e.customer_id) AS active_customers,
                   cs.cohort_size,
                   ROUND(
                       100.0 * COUNT(DISTINCT e.customer_id) / cs.cohort_size, 2
                   ) AS retention_pct,
                   ROUND(SUM(e.revenue), 2) AS revenue
            FROM enriched e
            JOIN cohort_size cs ON cs.cohort_month = e.cohort_month
            GROUP BY e.cohort_month, e.activity_month, e.month_index, cs.cohort_size
            ORDER BY e.cohort_month, e.activity_month
        """,
        "postgres": """
            WITH first_purchase AS (
                SELECT o.customer_id AS customer_id,
                       MIN(to_char(date_trunc('month', p.paid_at), 'YYYY-MM')) AS cohort_month
                FROM orders o
                JOIN payments p ON p.order_id = o.id AND p.status = 'paid'
                WHERE o.status <> 'cancelled'
                GROUP BY o.customer_id
            ),
            cohort_size AS (
                SELECT cohort_month, COUNT(*) AS cohort_size
                FROM first_purchase
                GROUP BY cohort_month
            ),
            activity AS (
                SELECT o.customer_id AS customer_id,
                       to_char(date_trunc('month', p.paid_at), 'YYYY-MM') AS activity_month,
                       SUM(oi.quantity * oi.unit_price - oi.discount) AS revenue
                FROM orders o
                JOIN payments p ON p.order_id = o.id AND p.status = 'paid'
                JOIN order_items oi ON oi.order_id = o.id
                WHERE o.status <> 'cancelled'
                GROUP BY o.customer_id, date_trunc('month', p.paid_at)
            ),
            enriched AS (
                SELECT f.cohort_month AS cohort_month,
                       a.activity_month AS activity_month,
                       (
                           EXTRACT(YEAR FROM to_date(a.activity_month, 'YYYY-MM'))
                           - EXTRACT(YEAR FROM to_date(f.cohort_month, 'YYYY-MM'))
                       ) * 12
                       + (
                           EXTRACT(MONTH FROM to_date(a.activity_month, 'YYYY-MM'))
                           - EXTRACT(MONTH FROM to_date(f.cohort_month, 'YYYY-MM'))
                       ) AS month_index,
                       a.customer_id AS customer_id,
                       a.revenue AS revenue
                FROM activity a
                JOIN first_purchase f ON f.customer_id = a.customer_id
            )
            SELECT e.cohort_month,
                   e.activity_month,
                   e.month_index::integer AS month_index,
                   COUNT(DISTINCT e.customer_id) AS active_customers,
                   cs.cohort_size,
                   ROUND(
                       100.0 * COUNT(DISTINCT e.customer_id) / cs.cohort_size, 2
                   ) AS retention_pct,
                   ROUND(SUM(e.revenue), 2) AS revenue
            FROM enriched e
            JOIN cohort_size cs ON cs.cohort_month = e.cohort_month
            GROUP BY e.cohort_month, e.activity_month, e.month_index, cs.cohort_size
            ORDER BY e.cohort_month, e.activity_month
        """,
    },
}

QUERY_NAMES = tuple(QUERIES)
DEFAULT_LIMIT = 10


def _validate_dialect(dialect: str) -> Dialect:
    if dialect not in ("sqlite", "postgres"):
        raise ValueError(f"dialeto não suportado: {dialect}")
    return dialect  # type: ignore[return-value]


def query_sql(name: str, dialect: Dialect = "sqlite") -> str:
    """Retorna o SQL nomeado, validando dialeto e nome."""
    if name not in QUERIES:
        raise KeyError(f"consulta desconhecida: {name}")
    return QUERIES[name][_validate_dialect(dialect)]


def _fetch(
    connection: sqlite3.Connection,
    name: str,
    dialect: Dialect,
    params: tuple[object, ...] = (),
) -> list[sqlite3.Row]:
    return list(connection.execute(query_sql(name, dialect), params).fetchall())


def revenue_by_month(
    connection: sqlite3.Connection, dialect: Dialect = "sqlite"
) -> list[RevenueByMonth]:
    """Receita por mês de pagamento confirmado."""
    return [
        RevenueByMonth(
            month=row["month"],
            revenue=_money(row["revenue"]),
            paid_orders=int(row["paid_orders"]),
        )
        for row in _fetch(connection, "revenue_by_month", dialect)
    ]


def top_products(
    connection: sqlite3.Connection, *, limit: int = DEFAULT_LIMIT, dialect: Dialect = "sqlite"
) -> list[TopProduct]:
    """Top produtos por receita confirmada."""
    if limit <= 0:
        raise ValueError("limit deve ser positivo")
    return [
        TopProduct(
            product_id=int(row["product_id"]),
            name=row["name"],
            category=row["category"],
            units=int(row["units"]),
            revenue=_money(row["revenue"]),
        )
        for row in _fetch(connection, "top_products", dialect, (limit,))
    ]


def customers_without_purchase(
    connection: sqlite3.Connection, *, limit: int = DEFAULT_LIMIT, dialect: Dialect = "sqlite"
) -> list[CustomerWithoutPurchase]:
    """Clientes sem pedidos (LEFT JOIN ... IS NULL), com nome/e-mail mascarados."""
    if limit <= 0:
        raise ValueError("limit deve ser positivo")
    return [
        CustomerWithoutPurchase(
            customer_id=int(row["customer_id"]),
            masked_name=mask_name(row["name"]),
            masked_email=mask_email(row["email"]),
            created_at=row["created_at"],
        )
        for row in _fetch(connection, "customers_without_purchase", dialect, (limit,))
    ]


def average_ticket(connection: sqlite3.Connection, dialect: Dialect = "sqlite") -> AverageTicket:
    """Ticket médio de pedidos pagos com ao menos um item."""
    row = _fetch(connection, "average_ticket", dialect)[0]
    return AverageTicket(
        average_ticket=_money(row["average_ticket"]),
        order_count=int(row["order_count"]),
    )


def cohort(connection: sqlite3.Connection, dialect: Dialect = "sqlite") -> list[CohortRow]:
    """Retenção simples: coorte de primeiro pagamento x mês de atividade."""
    return [
        CohortRow(
            cohort_month=row["cohort_month"],
            activity_month=row["activity_month"],
            month_index=int(row["month_index"]),
            active_customers=int(row["active_customers"]),
            cohort_size=int(row["cohort_size"]),
            retention_pct=_money(row["retention_pct"]),
            revenue=_money(row["revenue"]),
        )
        for row in _fetch(connection, "cohort", dialect)
    ]


def run_all(
    connection: sqlite3.Connection, *, limit: int = DEFAULT_LIMIT, dialect: Dialect = "sqlite"
) -> dict[str, object]:
    """Executa todos os relatórios e devolve estruturas serializáveis."""
    return {
        "revenue_by_month": [row.as_dict() for row in revenue_by_month(connection, dialect)],
        "top_products": [
            row.as_dict() for row in top_products(connection, limit=limit, dialect=dialect)
        ],
        "customers_without_purchase": [
            row.as_dict()
            for row in customers_without_purchase(connection, limit=limit, dialect=dialect)
        ],
        "average_ticket": average_ticket(connection, dialect).as_dict(),
        "cohort": [row.as_dict() for row in cohort(connection, dialect)],
    }
