# Makefile  (Windows: winget install ezwinports.make)
# Makefile (Linux / macOS / WSL)
UV_RUN := uv run --env-file .env
TICKER ?= AAPL
MODE   ?= yoy
MODEL  ?= qwen2.5:3b

# Read .env so make itself can see its variables (not exported: uv loads them for Python).
-include .env

.PHONY: help install test demo-sec ui flow clean check-env debug-env pull run serve stop-model stop-all qdrant-up qdrant-down go

help:
	@echo "install   sync dependencies"
	@echo "test      run pytest"
	@echo "demo-sec  fetch one 10-Q section"
	@echo "ui        start NiceGUI app"
	@echo "flow      run Metaflow bake-off"
	@echo "clean     remove caches"
	@echo "go        qdrant-up + pull + run (TICKER=AAPL MODE=yoy)"
	@echo "qdrant-up   start Qdrant server (Docker)"
	@echo "qdrant-down stop Qdrant server"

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

pull:
	ollama pull $(MODEL)

run:
	$(UV_RUN) python -m wcr.main $(TICKER) --mode $(MODE)

# One command: start Qdrant, make sure the model is pulled, run the pipeline.
# Assumes Ollama is already running (the Windows app starts it automatically).
go: qdrant-up pull run

serve:
	ollama serve

stop-model:
	ollama stop $(MODEL)

# Stop everything `make go` started: Qdrant container, loaded model, Ollama itself.
# Leading "-" keeps going if one part is already stopped.
stop-all:
	-docker stop qdrant
	-ollama stop $(MODEL)
	-powershell -NoProfile -Command "Get-Process 'ollama*' -ErrorAction SilentlyContinue | Stop-Process -Force"

# Qdrant server + web UI at http://localhost:6333/dashboard (needs Docker Desktop running).
# Reuses the container if it exists, otherwise creates it. Data persists in ./qdrant_storage.
qdrant-up:
	docker start qdrant || docker run -d --name qdrant -p 6333:6333 -v "$(CURDIR)/qdrant_storage:/qdrant/storage" qdrant/qdrant

qdrant-down:
	docker stop qdrant