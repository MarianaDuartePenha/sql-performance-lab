"""Modelos de leitura (rows) dos relatórios analíticos."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any


@dataclass(frozen=True, slots=True)
class RevenueByMonth:
    """Receita confirmada por mês de pagamento."""

    month: str
    revenue: Decimal
    paid_orders: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "month": self.month,
            "revenue": f"{self.revenue:.2f}",
            "paid_orders": self.paid_orders,
        }


@dataclass(frozen=True, slots=True)
class TopProduct:
    """Produto com maior receita confirmada."""

    product_id: int
    name: str
    category: str
    units: int
    revenue: Decimal

    def as_dict(self) -> dict[str, Any]:
        return {
            "product_id": self.product_id,
            "name": self.name,
            "category": self.category,
            "units": self.units,
            "revenue": f"{self.revenue:.2f}",
        }


@dataclass(frozen=True, slots=True)
class CustomerWithoutPurchase:
    """Cliente sem nenhum pedido, com PII mascarada."""

    customer_id: int
    masked_name: str
    masked_email: str
    created_at: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "customer_id": self.customer_id,
            "masked_name": self.masked_name,
            "masked_email": self.masked_email,
            "created_at": self.created_at,
        }


@dataclass(frozen=True, slots=True)
class AverageTicket:
    """Ticket médio dos pedidos pagos que possuem itens."""

    average_ticket: Decimal
    order_count: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "average_ticket": f"{self.average_ticket:.2f}",
            "order_count": self.order_count,
        }


@dataclass(frozen=True, slots=True)
class CohortRow:
    """Retenção simples por coorte de primeiro pagamento."""

    cohort_month: str
    activity_month: str
    month_index: int
    active_customers: int
    cohort_size: int
    retention_pct: Decimal
    revenue: Decimal

    def as_dict(self) -> dict[str, Any]:
        return {
            "cohort_month": self.cohort_month,
            "activity_month": self.activity_month,
            "month_index": self.month_index,
            "active_customers": self.active_customers,
            "cohort_size": self.cohort_size,
            "retention_pct": f"{self.retention_pct:.2f}",
            "revenue": f"{self.revenue:.2f}",
        }
