"""Permite ``python -m sql_perf_lab``."""

from __future__ import annotations

import sys

from sql_perf_lab.main import main

if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main(sys.argv[1:]))
