"""Configuração por ambiente."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Settings:
    """Configuração da CLI e do benchmark."""

    db_path: str = "data/loja_01.db"
    seed: int = 42
    bench_runs: int = 5

    def __post_init__(self) -> None:
        if self.seed < 0:
            raise ValueError("seed não pode ser negativo")
        if not 1 <= self.bench_runs <= 100:
            raise ValueError("bench_runs deve estar entre 1 e 100")

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        """Lê ``SQL_PERF_DB_PATH``, ``SQL_PERF_SEED`` e ``SQL_PERF_BENCH_RUNS``."""
        source = os.environ if env is None else env
        return cls(
            db_path=source.get("SQL_PERF_DB_PATH", "data/loja_01.db"),
            seed=int(source.get("SQL_PERF_SEED", "42")),
            bench_runs=int(source.get("SQL_PERF_BENCH_RUNS", "5")),
        )
