"""CLI para gerar dataset e executar relatórios analíticos."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from sql_perf_lab.application.analytics import (
    DEFAULT_LIMIT,
    QUERY_NAMES,
    average_ticket,
    cohort,
    customers_without_purchase,
    revenue_by_month,
    run_all,
    top_products,
)
from sql_perf_lab.config import Settings
from sql_perf_lab.infrastructure.database import session
from sql_perf_lab.infrastructure.dataset import DatasetSizes, rebuild_dataset

_KIND_CHOICES = ("all", *QUERY_NAMES)


def _remove_database(path: Path) -> None:
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(f"{path}{suffix}")
        if candidate.exists():
            candidate.unlink()


def _build_parser(settings: Settings) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sql-perf-lab",
        description="Modelagem, índices e análise SQL do e-commerce loja_01.",
    )
    parser.add_argument("--db", default=settings.db_path, help="arquivo SQLite de trabalho")
    subparsers = parser.add_subparsers(dest="command", required=True)

    generate = subparsers.add_parser("generate", help="gera o dataset sintético")
    generate.add_argument("--customers", type=int, default=10_000)
    generate.add_argument("--products", type=int, default=400)
    generate.add_argument("--orders", type=int, default=50_000)
    generate.add_argument("--seed", type=int, default=settings.seed)
    generate.add_argument("--force", action="store_true", help="sobrescreve o arquivo")

    report = subparsers.add_parser("report", help="executa um relatório")
    report.add_argument("--query", choices=_KIND_CHOICES, default="all")
    report.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    report.add_argument("--json", action="store_true", help="saída JSON")

    return parser


def _print_table(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> None:
    widths = [len(header) for header in headers]
    for row in rows:
        for index, value in enumerate(row):
            widths[index] = max(widths[index], len(str(value)))
    template = " | ".join(f"{{:<{width}}}" for width in widths)
    print(template.format(*headers))
    print("-+-".join("-" * width for width in widths))
    for row in rows:
        print(template.format(*(str(value) for value in row)))


def _render_query(connection: sqlite3.Connection, query: str, limit: int) -> Any:
    if query == "revenue_by_month":
        return [row.as_dict() for row in revenue_by_month(connection)]
    if query == "top_products":
        return [row.as_dict() for row in top_products(connection, limit=limit)]
    if query == "customers_without_purchase":
        return [row.as_dict() for row in customers_without_purchase(connection, limit=limit)]
    if query == "average_ticket":
        return average_ticket(connection).as_dict()
    if query == "cohort":
        return [row.as_dict() for row in cohort(connection)]
    return run_all(connection, limit=limit)


def _print_human(payload: Any, query: str) -> None:
    if query == "average_ticket":
        print(f"ticket médio: {payload['average_ticket']} ({payload['order_count']} pedidos)")
        return
    if query == "all":
        for section, value in payload.items():
            print(f"\n## {section}")
            _print_human(value, section)
        return
    if not payload:
        print("sem dados")
        return

    if query == "revenue_by_month":
        _print_table(
            ("mês", "receita", "pedidos pagos"),
            [(row["month"], row["revenue"], row["paid_orders"]) for row in payload],
        )
    elif query == "top_products":
        _print_table(
            ("id", "produto", "categoria", "unidades", "receita"),
            [
                (
                    row["product_id"],
                    row["name"],
                    row["category"],
                    row["units"],
                    row["revenue"],
                )
                for row in payload
            ],
        )
    elif query == "customers_without_purchase":
        _print_table(
            ("id", "nome", "e-mail", "criado em"),
            [
                (
                    row["customer_id"],
                    row["masked_name"],
                    row["masked_email"],
                    row["created_at"],
                )
                for row in payload
            ],
        )
    elif query == "cohort":
        _print_table(
            ("coorte", "atividade", "mês", "ativos", "tamanho", "retenção %", "receita"),
            [
                (
                    row["cohort_month"],
                    row["activity_month"],
                    row["month_index"],
                    row["active_customers"],
                    row["cohort_size"],
                    row["retention_pct"],
                    row["revenue"],
                )
                for row in payload
            ],
        )


def main(argv: Sequence[str] | None = None) -> int:
    """Ponto de entrada da CLI; retorna código de saída."""
    try:
        settings = Settings.from_env()
        args = _build_parser(settings).parse_args(argv)
        database = Path(args.db)

        if args.command == "generate":
            if database.exists() and not args.force:
                print(
                    f"erro: {database} já existe; use --force para sobrescrever",
                    file=sys.stderr,
                )
                return 2
            _remove_database(database)
            with session(database) as connection:
                counts = rebuild_dataset(
                    connection,
                    sizes=DatasetSizes(
                        customers=args.customers,
                        products=args.products,
                        orders=args.orders,
                    ),
                    seed=args.seed,
                )
            print(json.dumps(counts, ensure_ascii=False))
            return 0

        if not database.exists():
            print(f"erro: banco não encontrado: {database}", file=sys.stderr)
            return 2

        with session(database) as connection:
            payload = _render_query(connection, args.query, args.limit)

        if args.json or args.query == "all":
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            _print_human(payload, args.query)
        return 0
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 2
