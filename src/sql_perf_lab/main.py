"""Composition root da CLI."""

from __future__ import annotations

import sys
from collections.abc import Sequence

from sql_perf_lab.interfaces.cli import main as cli_main


def main(argv: Sequence[str] | None = None) -> int:
    """Delega para a CLI."""
    return cli_main(argv)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main(sys.argv[1:]))
