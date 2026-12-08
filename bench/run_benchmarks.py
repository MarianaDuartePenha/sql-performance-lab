"""Benchmark honesto: EXPLAIN QUERY PLAN + tempo antes/depois dos índices.

Uso:
    uv run python bench/run_benchmarks.py

Sem PostgreSQL local, o benchmark usa SQLite (std lib). As migrations em
``migrations/`` são PostgreSQL e as consultas têm variante PostgreSQL em
``src/sql_perf_lab/application/analytics.py``. O README declara essa escolha.
"""

from __future__ import annotations

import sqlite3
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from sql_perf_lab.application.analytics import QUERY_NAMES, query_sql
from sql_perf_lab.infrastructure.database import (
    INDEX_SQL,
    connect,
)
from sql_perf_lab.infrastructure.dataset import DatasetSizes, generate_dataset

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "bench" / "bench.db"
RESULTS_PATH = ROOT / "bench" / "results.md"
RUNS = 5
SEED = 42
SIZES = DatasetSizes(customers=10_000, products=400, orders=50_000)


def _plan(connection: sqlite3.Connection, sql: str, params: tuple[object, ...]) -> str:
    rows = connection.execute("EXPLAIN QUERY PLAN " + sql, params).fetchall()
    return " | ".join(str(row["detail"]) for row in rows)


def _measure(
    connection: sqlite3.Connection,
    name: str,
    params: tuple[object, ...],
    runs: int = RUNS,
) -> tuple[float, int, str]:
    sql = query_sql(name, "sqlite")
    plan = _plan(connection, sql, params)
    # Aquecimento: cache de páginas e plano já resolvido.
    connection.execute(sql, params).fetchall()
    samples: list[float] = []
    row_count = 0
    for _ in range(runs):
        started = time.perf_counter()
        rows = connection.execute(sql, params).fetchall()
        samples.append((time.perf_counter() - started) * 1000)
        row_count = len(rows)
    return statistics.median(samples), row_count, plan


def _params_for(name: str) -> tuple[object, ...]:
    if name in {"top_products", "customers_without_purchase"}:
        return (10,)
    return ()


def _format_plan(plan: str) -> str:
    return plan.replace("|", "\\|")


def main() -> int:
    bench_dir = DB_PATH.parent
    bench_dir.mkdir(parents=True, exist_ok=True)
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(f"{DB_PATH}{suffix}")
        if candidate.exists():
            candidate.unlink()

    connection = connect(DB_PATH)
    try:
        counts = generate_dataset(connection, sizes=SIZES, seed=SEED, indexes=False)
        before: dict[str, tuple[float, int, str]] = {}
        for name in QUERY_NAMES:
            before[name] = _measure(connection, name, _params_for(name))

        connection.executescript(INDEX_SQL)
        connection.execute("ANALYZE")
        connection.commit()

        after: dict[str, tuple[float, int, str]] = {}
        for name in QUERY_NAMES:
            after[name] = _measure(connection, name, _params_for(name))
    finally:
        connection.close()

    generated_at = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    lines: list[str] = [
        "# Benchmark SQL — loja_01",
        "",
        f"Gerado em **{generated_at}** por `bench/run_benchmarks.py`.",
        "",
        "## Ambiente",
        "",
        f"- Python: `{sys.version.split()[0]}`",
        f"- SQLite: `{sqlite3.sqlite_version}`",
        "- Dialeto do benchmark: **SQLite** (fallback local; migrations são PostgreSQL).",
        "- `PRAGMA journal_mode=WAL`, `synchronous=NORMAL`, `ANALYZE` após carga.",
        f"- Dataset determinístico (seed `{SEED}`): "
        + ", ".join(f"{table}={value:,}".replace(",", ".") for table, value in counts.items()),
        f"- Mediana de **{RUNS} execuções** por consulta, após aquecimento.",
        "- `EXPLAIN QUERY PLAN` capturado antes e depois de `002_indexes.sql`.",
        "",
        "## Resumo",
        "",
        "| Consulta | Linhas | Antes (ms) | Depois (ms) | Ganho |",
        "|---|---:|---:|---:|---:|",
    ]

    for name in QUERY_NAMES:
        before_ms, rows, _ = before[name]
        after_ms, _, _ = after[name]
        speedup = (before_ms / after_ms) if after_ms > 0 else float("inf")
        lines.append(f"| `{name}` | {rows} | {before_ms:.2f} | {after_ms:.2f} | {speedup:.2f}x |")

    lines.extend(
        [
            "",
            "> Ganho = tempo antes / tempo depois. Valores abaixo de 1,00x mostram "
            "regressão ou ruído; todos os números são de execução real nesta máquina.",
            "",
            "## Planos antes/depois",
            "",
        ]
    )

    for name in QUERY_NAMES:
        before_ms, rows, before_plan = before[name]
        after_ms, after_rows, after_plan = after[name]
        lines.extend(
            [
                f"### `{name}`",
                "",
                f"- Linhas: {rows} -> {after_rows}",
                f"- Mediana: {before_ms:.2f} ms -> {after_ms:.2f} ms",
                "",
                "**Antes:**",
                "```text",
                _format_plan(before_plan),
                "```",
                "",
                "**Depois:**",
                "```text",
                _format_plan(after_plan),
                "```",
                "",
            ]
        )

    lines.extend(
        [
            "## Metodologia e limitações",
            "",
            "1. O banco é criado sem os índices de `002_indexes.sql` e carregado com "
            "10.000 clientes / 50.000 pedidos.",
            "2. Cada consulta roda uma vez para aquecer e depois 5 vezes; usa-se a mediana.",
            "3. Os índices são criados, `ANALYZE` é executado e as mesmas consultas rodam de novo.",
            "4. O tempo inclui executar e materializar as linhas em Python (`fetchall`).",
            "5. SQLite é single-thread e o cache do SO influencia; os números provam a "
            "direção do plano, não um SLA de produção.",
            "6. Em PostgreSQL, validar com `EXPLAIN (ANALYZE, BUFFERS)` e `pg_stat_statements`; "
            "o schema e os índices equivalentes estão em `migrations/`.",
            "",
        ]
    )

    RESULTS_PATH.write_text("\n".join(lines), encoding="utf-8")
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(f"{DB_PATH}{suffix}")
        if candidate.exists():
            candidate.unlink()
    print(f"resultados gravados em {RESULTS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
