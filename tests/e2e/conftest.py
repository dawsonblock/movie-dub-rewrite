"""E2E test configuration.

Adds the ``--fast`` flag to skip slow soak tests (default: fast mode skips
them). Use ``--run-slow`` or ``RUN_SLOW=1`` to enable them.

Usage::

    pytest -q --fast           # skip soak tests (default)
    pytest -q --run-slow       # run soak tests
    RUN_SLOW=1 pytest -q       # same via env var
"""

from __future__ import annotations

import os

import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--fast",
        action="store_true",
        default=False,
        help="Skip slow soak tests (default behaviour; explicit for clarity).",
    )
    parser.addoption(
        "--run-slow",
        action="store_true",
        default=False,
        help="Run slow soak tests (large-file, memory profiling).",
    )


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "slow: marks tests as slow (deselect with --fast)")


# Expose RUN_SLOW to test modules via environment.
if "--run-slow" in os.sys.argv:
    os.environ["RUN_SLOW"] = "1"
