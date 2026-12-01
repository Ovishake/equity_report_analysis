# Makefile  (Windows: winget install ezwinports.make)
# Makefile (Linux / macOS / WSL)
UV_RUN := uv run --env-file .env

# Read .env so make itself can see its variables (not exported: uv loads them for Python).
-include .env

.PHONY: help install test demo-sec ui flow clean check-env debug-env

help:
	@echo "install   sync dependencies"
	@echo "test      run pytest"
	@echo "demo-sec  fetch one 10-Q section"
	@echo "ui        start NiceGUI app"
	@echo "flow      run Metaflow bake-off"
	@echo "clean     remove caches"

install:
	uv sync

test:
	$(UV_RUN) pytest -q

demo-sec:
	$(UV_RUN) python -m wcr.demo_sec

ui:
	$(UV_RUN) python -m wcr.app

flow:
	$(UV_RUN) python flows/bakeoff.py run --max-workers 1

clean:
	$(UV_RUN) python -c "import shutil, pathlib; [shutil.rmtree(p, ignore_errors=True) for p in ['.pytest_cache', '.ruff_cache', *pathlib.Path('.').rglob('__pycache__')]]"

check-env:
	$(UV_RUN) python -c "import os; [print(k, 'set' if os.environ.get(k) else 'MISSING') for k in ['EDGAR_IDENTITY']]"

debug-env:
	@echo file: [$(wildcard .env)]
	@echo make sees: [$(if $(EDGAR_IDENTITY),yes,no)]