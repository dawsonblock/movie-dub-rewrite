.PHONY: install install-dev install-full test lint type check fmt soak clean proof

# Use venv python if available, else system python.
PYTHON := $(shell [ -x .venv/bin/python ] && echo .venv/bin/python || echo python)

## Install the engine (core only, pyyaml)
install:
	$(PYTHON) -m pip install ./

## Install with dev deps (pytest, ruff, black, mypy)
install-dev:
	$(PYTHON) -m pip install -e ".[dev]"

## Install with full ML deps (mlx-audio, librosa, etc.) — model host only
install-full:
	$(PYTHON) -m pip install -e ".[full,dev]"

## Run the unit + swap-test suite (fast, no models)
test:
	$(PYTHON) -m pytest -q

## Run the full quality gate: ruff + black + mypy + pytest
check: lint type test

## Ruff lint (must be clean)
lint:
	$(PYTHON) -m ruff check src tests

## Black format check (must be clean)
fmt:
	$(PYTHON) -m black --check src tests

## Mypy strict type-check (must be clean)
type:
	$(PYTHON) -m mypy src/engine

## Auto-fix lint + format
fix:
	$(PYTHON) -m ruff check --fix src tests
	$(PYTHON) -m black src tests

## Run slow soak tests (10k segments, memory profiling)
soak:
	RUN_SLOW=1 $(PYTHON) -m pytest -q tests/e2e/test_large_file.py

## Full proof gate (needs model host + pyvt venv + Qwen3 model)
proof:
	$(PYTHON) -m pytest -q
	$(PYTHON) -m engine --input assets/sample.mp4 --output /tmp/proof_out.mp4 --config configs/default.yaml

## Clean build artifacts
clean:
	rm -rf build/ dist/ *.egg-info src/*.egg-info
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .mypy_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .ruff_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
