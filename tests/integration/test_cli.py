"""Testes da CLI e da configuração."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sql_perf_lab.config import Settings
from sql_perf_lab.interfaces.cli import main
from sql_perf_lab.main import main as composition_main


def _generate(db: Path, *, customers: int = 25, orders: int = 80) -> int:
    return main(
        [
            "--db",
            str(db),
            "generate",
            "--customers",
            str(customers),
            "--products",
            "10",
            "--orders",
            str(orders),
            "--seed",
            "3",
        ]
    )


def test_generate_then_json_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db = tmp_path / "loja.db"
    assert _generate(db) == 0
    counts = json.loads(capsys.readouterr().out)
    assert counts["customers"] == 25
    assert counts["orders"] == 80

    assert main(["--db", str(db), "report", "--query", "revenue_by_month", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert isinstance(payload, list)
    assert payload
    assert "month" in payload[0]


def test_report_masks_customer_pii(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db = tmp_path / "loja.db"
    assert _generate(db, customers=200, orders=10) == 0
    capsys.readouterr()
    assert main(["--db", str(db), "report", "--query", "customers_without_purchase", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload
    assert all("***@" in row["masked_email"] for row in payload)
    assert all("@" not in row["masked_name"] for row in payload)


def test_human_reports(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db = tmp_path / "loja.db"
    assert _generate(db) == 0
    capsys.readouterr()
    for query in ("revenue_by_month", "top_products", "customers_without_purchase", "cohort"):
        assert main(["--db", str(db), "report", "--query", query]) == 0
        output = capsys.readouterr().out
        assert output


def test_average_ticket_human(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db = tmp_path / "loja.db"
    assert _generate(db) == 0
    capsys.readouterr()
    assert main(["--db", str(db), "report", "--query", "average_ticket"]) == 0
    assert "ticket médio" in capsys.readouterr().out


def test_report_all_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db = tmp_path / "loja.db"
    assert _generate(db) == 0
    capsys.readouterr()
    assert main(["--db", str(db), "report", "--query", "all"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert "cohort" in payload


def test_generate_existing_requires_force(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db = tmp_path / "loja.db"
    assert _generate(db) == 0
    assert _generate(db) == 2
    assert "já existe" in capsys.readouterr().err
    assert (
        main(
            [
                "--db",
                str(db),
                "generate",
                "--customers",
                "5",
                "--products",
                "5",
                "--orders",
                "5",
                "--force",
            ]
        )
        == 0
    )


def test_missing_database(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--db", str(tmp_path / "nope.db"), "report"]) == 2
    assert "não encontrado" in capsys.readouterr().err


def test_invalid_sizes_return_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert _generate(tmp_path / "loja.db", customers=0) == 2
    assert "erro" in capsys.readouterr().err


def test_settings_from_env() -> None:
    settings = Settings.from_env(
        {"SQL_PERF_DB_PATH": ":memory:", "SQL_PERF_SEED": "9", "SQL_PERF_BENCH_RUNS": "3"}
    )
    assert settings.db_path == ":memory:"
    assert settings.seed == 9
    assert settings.bench_runs == 3
    with pytest.raises(ValueError):
        Settings(seed=-1)
    with pytest.raises(ValueError):
        Settings(bench_runs=0)


def test_composition_root(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    db = tmp_path / "loja.db"
    assert composition_main(["--db", str(db), "generate", "--customers", "5", "--orders", "5"]) == 0
    capsys.readouterr()
    assert composition_main(["--db", str(db), "report", "--query", "average_ticket"]) == 0
    assert "ticket médio" in capsys.readouterr().out
